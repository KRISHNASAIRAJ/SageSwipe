-- SageSwipe MVP schema. Paste into Supabase → SQL Editor → Run.
-- Every monetary value is an integer in PAISE. Multipliers are basis points (500 = 5%).

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS cards (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  issuer            text NOT NULL,
  network           text NOT NULL DEFAULT 'Visa',
  last4             text NOT NULL CHECK (last4 ~ '^[0-9]{4}$'),
  annual_fee_paise  bigint NOT NULL DEFAULT 0 CHECK (annual_fee_paise >= 0),
  fee_waiver_paise  bigint NOT NULL DEFAULT 0 CHECK (fee_waiver_paise >= 0),
  created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS category_caps (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  card_id       uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  category      text NOT NULL,                 -- 'amazon','groceries','travel','fuel','general'
  cap_paise     bigint NOT NULL CHECK (cap_paise >= 0),
  period        text NOT NULL DEFAULT 'monthly',
  scope         text NOT NULL DEFAULT 'category' CHECK (scope IN ('category','card_total')),
  UNIQUE (card_id, category, period)
);

CREATE TABLE IF NOT EXISTS reward_rules (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  card_id          uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  category         text NOT NULL,
  multiplier_bps   integer NOT NULL CHECK (multiplier_bps >= 0),
  cap_id           uuid REFERENCES category_caps(id) ON DELETE SET NULL,
  exclusion_notes  text NOT NULL DEFAULT '',
  confidence       real NOT NULL DEFAULT 0.9,   -- LLM extraction confidence
  source_clause    text NOT NULL DEFAULT '',    -- e.g. 'HDFC-MITC#4.2'
  created_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (card_id, category)
);

CREATE TABLE IF NOT EXISTS milestones (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  card_id             uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  spend_target_paise  bigint NOT NULL CHECK (spend_target_paise > 0),
  reward_value_paise  bigint NOT NULL CHECK (reward_value_paise >= 0),
  period              text NOT NULL DEFAULT 'monthly',
  progress_paise      bigint NOT NULL DEFAULT 0,
  UNIQUE (card_id, spend_target_paise, period)
);

CREATE TABLE IF NOT EXISTS learned_exclusions (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  card_id           uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  merchant_pattern  text NOT NULL DEFAULT '',
  mcc               text,
  confidence        real NOT NULL DEFAULT 0.5,
  evidence          text NOT NULL DEFAULT '',
  created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS statements (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  card_id      uuid REFERENCES cards(id) ON DELETE SET NULL,
  period       text NOT NULL,                  -- 'YYYY-MM'
  file_ref     text,                           -- storage path (deleted after parse)
  parsed_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS transactions (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id                uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  card_id                uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  statement_id           uuid REFERENCES statements(id) ON DELETE SET NULL,
  merchant               text NOT NULL,
  mcc                    text NOT NULL DEFAULT '0000',
  category               text NOT NULL DEFAULT 'general',
  amount_paise           bigint NOT NULL CHECK (amount_paise > 0),
  tx_date                date NOT NULL DEFAULT CURRENT_DATE,
  reward_predicted_paise bigint NOT NULL DEFAULT 0,
  reward_posted_paise    bigint,
  review_required        boolean NOT NULL DEFAULT false,
  created_at             timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS plans (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  month               text NOT NULL,           -- 'YYYY-MM'
  expected_reward_paise bigint NOT NULL DEFAULT 0,
  solver_status       text NOT NULL DEFAULT '',
  created_at          timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, month)
);

CREATE TABLE IF NOT EXISTS plan_allocations (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  plan_id             uuid NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  transaction_id      uuid REFERENCES transactions(id) ON DELETE SET NULL,
  item_id             text,                    -- expected future spend bucket (no tx row yet)
  category            text NOT NULL DEFAULT 'general',
  card_id             uuid NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
  allocated_paise     bigint NOT NULL CHECK (allocated_paise >= 0),
  split_from_purchase boolean NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS recommendations (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  context       jsonb NOT NULL DEFAULT '{}'::jsonb,
  ranked_cards  jsonb NOT NULL DEFAULT '[]'::jsonb,
  chosen_card   uuid REFERENCES cards(id) ON DELETE SET NULL,
  reason        text NOT NULL DEFAULT '',
  created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reconciliations (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  statement_id       uuid REFERENCES statements(id) ON DELETE CASCADE,
  user_id            uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  predicted_paise    bigint NOT NULL DEFAULT 0,
  posted_paise       bigint NOT NULL DEFAULT 0,
  error_paise        bigint NOT NULL DEFAULT 0,
  probable_cause     text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS offers (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  merchant     text NOT NULL,
  bank         text NOT NULL DEFAULT '',
  discount     text NOT NULL DEFAULT '',
  min_amount_paise bigint NOT NULL DEFAULT 0,
  expires      date,
  source_url   text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS deal_stacks (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  purchase_id   text NOT NULL,
  components    jsonb NOT NULL DEFAULT '[]'::jsonb,
  total_saving_paise bigint NOT NULL DEFAULT 0
);

-- Indexes for the queries the engines actually run
CREATE INDEX IF NOT EXISTS idx_tx_user_date  ON transactions(user_id, tx_date DESC);
CREATE INDEX IF NOT EXISTS idx_tx_card_cat   ON transactions(card_id, category);
CREATE INDEX IF NOT EXISTS idx_rules_card    ON reward_rules(card_id);
CREATE INDEX IF NOT EXISTS idx_caps_card     ON category_caps(card_id);
CREATE INDEX IF NOT EXISTS idx_ms_card       ON milestones(card_id);

-- ===== ROW LEVEL SECURITY on EVERY user-owned table =====
ALTER TABLE cards              ENABLE ROW LEVEL SECURITY;
ALTER TABLE category_caps      ENABLE ROW LEVEL SECURITY;
ALTER TABLE reward_rules       ENABLE ROW LEVEL SECURITY;
ALTER TABLE milestones         ENABLE ROW LEVEL SECURITY;
ALTER TABLE learned_exclusions ENABLE ROW LEVEL SECURITY;
ALTER TABLE statements         ENABLE ROW LEVEL SECURITY;
ALTER TABLE transactions       ENABLE ROW LEVEL SECURITY;
ALTER TABLE plans              ENABLE ROW LEVEL SECURITY;
ALTER TABLE plan_allocations   ENABLE ROW LEVEL SECURITY;
ALTER TABLE recommendations    ENABLE ROW LEVEL SECURITY;
ALTER TABLE reconciliations    ENABLE ROW LEVEL SECURITY;
ALTER TABLE offers             ENABLE ROW LEVEL SECURITY;
ALTER TABLE deal_stacks        ENABLE ROW LEVEL SECURITY;

-- Child tables check ownership through their parent card/plan/statement.
-- Helper function keeps policies short and readable.
CREATE OR REPLACE FUNCTION public.owns_card(c uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (SELECT 1 FROM public.cards WHERE id = c AND user_id = auth.uid());
$$;

CREATE OR REPLACE FUNCTION public.owns_plan(p uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (SELECT 1 FROM public.plans WHERE id = p AND user_id = auth.uid());
$$;

CREATE OR REPLACE FUNCTION public.owns_statement(s uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (SELECT 1 FROM public.statements WHERE id = s AND user_id = auth.uid());
$$;

DROP POLICY IF EXISTS own_cards ON cards;
CREATE POLICY own_cards ON cards FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS own_caps ON category_caps;
CREATE POLICY own_caps ON category_caps FOR ALL TO authenticated
  USING (public.owns_card(card_id)) WITH CHECK (public.owns_card(card_id));

DROP POLICY IF EXISTS own_rules ON reward_rules;
CREATE POLICY own_rules ON reward_rules FOR ALL TO authenticated
  USING (public.owns_card(card_id)) WITH CHECK (public.owns_card(card_id));

DROP POLICY IF EXISTS own_milestones ON milestones;
CREATE POLICY own_milestones ON milestones FOR ALL TO authenticated
  USING (public.owns_card(card_id)) WITH CHECK (public.owns_card(card_id));

DROP POLICY IF EXISTS own_exclusions ON learned_exclusions;
CREATE POLICY own_exclusions ON learned_exclusions FOR ALL TO authenticated
  USING (public.owns_card(card_id)) WITH CHECK (public.owns_card(card_id));

DROP POLICY IF EXISTS own_statements ON statements;
CREATE POLICY own_statements ON statements FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS own_transactions ON transactions;
CREATE POLICY own_transactions ON transactions FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS own_plans ON plans;
CREATE POLICY own_plans ON plans FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS own_allocations ON plan_allocations;
CREATE POLICY own_allocations ON plan_allocations FOR ALL TO authenticated
  USING (public.owns_plan(plan_id)) WITH CHECK (public.owns_plan(plan_id));

DROP POLICY IF EXISTS own_recommendations ON recommendations;
CREATE POLICY own_recommendations ON recommendations FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS own_reconciliations ON reconciliations;
CREATE POLICY own_reconciliations ON reconciliations FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

DROP POLICY IF EXISTS own_deal_stacks ON deal_stacks;
CREATE POLICY own_deal_stacks ON deal_stacks FOR ALL TO authenticated
  USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- Public reference data: readable by everyone, writable by service role only
ALTER TABLE offers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS read_offers ON offers;
CREATE POLICY read_offers ON offers FOR SELECT TO authenticated USING (true);