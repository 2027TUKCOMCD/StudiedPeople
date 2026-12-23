-- SpoofGuard Sim 세 계층 스키마 v1 (docs/design-3tier.md 5장)
-- 실행 한 건 = runs 한 행. 통계(condition_stats)는 실험이 끝날 때 Python(experiments.py)으로 계산해 넣는다.

CREATE TABLE param_sets (
    id          bigserial PRIMARY KEY,
    sha256      text NOT NULL UNIQUE,
    body        jsonb NOT NULL,                 -- detector_params.json 내용
    source      text NOT NULL,                  -- package | calibrate
    job_id      uuid,
    active      boolean NOT NULL DEFAULT false,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX param_sets_one_active ON param_sets (active) WHERE active;

CREATE TABLE datasets (
    id               bigserial PRIMARY KEY,
    kind             text NOT NULL,             -- ml_dataset (AIS 샘플·해도는 이미지 안 파일)
    name             text NOT NULL,
    source           text,
    license          text,
    redistributable  boolean NOT NULL DEFAULT false,
    path             text,
    sha256           text,
    bytes            bigint,
    meta             jsonb,
    job_id           uuid,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE models (
    id            bigserial PRIMARY KEY,
    kind          text NOT NULL DEFAULT 'logistic',
    sha256        text NOT NULL UNIQUE,
    weights       jsonb NOT NULL,               -- ml_model.json 내용
    metrics       jsonb,                        -- 교차 검증 지표(cv)
    dataset_id    bigint REFERENCES datasets(id),
    code_version  text,
    source        text NOT NULL,                -- package | ml_train
    job_id        uuid,
    active        boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX models_one_active ON models (active) WHERE active;

CREATE TABLE jobs (
    id                uuid PRIMARY KEY,
    kind              text NOT NULL,
    params            jsonb NOT NULL,
    params_key        text NOT NULL,            -- 캐시 키: 같은 키의 끝난 작업이 있으면 다시 돌리지 않는다
    status            text NOT NULL DEFAULT 'queued'
                      CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    progress          real NOT NULL DEFAULT 0,
    message           text,
    subject           text NOT NULL,            -- X-Portal-User(서명 링크의 subject), 로컬은 local
    runs_estimate     integer,
    attempts          integer NOT NULL DEFAULT 0,
    cancel_requested  boolean NOT NULL DEFAULT false,
    worker            text,
    code_version      text NOT NULL,
    param_set_id      bigint REFERENCES param_sets(id),
    model_id          bigint REFERENCES models(id),
    error             jsonb,
    result            jsonb,
    heartbeat_at      timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    started_at        timestamptz,
    finished_at       timestamptz
);
CREATE INDEX jobs_queue ON jobs (created_at) WHERE status = 'queued';
CREATE INDEX jobs_done_key ON jobs (params_key) WHERE status = 'done';
CREATE INDEX jobs_recent ON jobs (created_at DESC);

CREATE TABLE experiments (
    id                  bigserial PRIMARY KEY,
    job_id              uuid REFERENCES jobs(id) ON DELETE SET NULL,   -- 명령줄 결과를 가져온 실험은 null
    name                text NOT NULL,
    description         text,
    config              jsonb NOT NULL,
    resolved            jsonb,
    config_sha256       text NOT NULL,
    code_version        text NOT NULL,
    detector_type       text NOT NULL,
    profile             text NOT NULL,
    detector_params_id  bigint REFERENCES param_sets(id),
    model_id            bigint REFERENCES models(id),
    summary             jsonb,                  -- definitions·findings·highlights (conditions 제외)
    report_path         text,
    total_runs          integer NOT NULL,
    elapsed_s           real,
    source              text NOT NULL,          -- job | import
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE runs (
    id                 bigserial PRIMARY KEY,
    experiment_id      bigint NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    run_id             integer NOT NULL,        -- runs.csv의 run_id
    scenario           text NOT NULL,
    spoof_type         text NOT NULL,
    rate               double precision,
    avoidance          boolean NOT NULL,
    detector           boolean NOT NULL,
    detector_type      text NOT NULL,
    threshold          double precision,
    seed               integer NOT NULL,
    collided           boolean NOT NULL,
    collision_t        double precision,
    collision_target   integer,
    min_range          double precision,
    min_range_t        double precision,
    min_range_target   integer,
    near_miss          boolean NOT NULL,
    alarm_t            double precision,
    detected           boolean,
    false_alarm        boolean,
    detect_delay       double precision,
    max_xte            double precision,
    colreg_violations  integer,
    first_violation_t  double precision,
    avoid_active_s     double precision,
    pinned             boolean NOT NULL DEFAULT false,
    frames_path        text                     -- 고정한 실행만. 없으면 같은 입력으로 다시 계산한다
);
CREATE UNIQUE INDEX runs_condition_seed ON runs (experiment_id, scenario, spoof_type, coalesce(rate, -1), avoidance,
                                                  detector, detector_type, coalesce(threshold, -1), seed);
CREATE INDEX runs_experiment ON runs (experiment_id, run_id);

CREATE TABLE condition_stats (
    experiment_id           bigint NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    cond_index              integer NOT NULL,
    scenario                text NOT NULL,
    scenario_label          text,
    spoof_type              text NOT NULL,
    spoof_label             text,
    rate                    double precision,
    avoidance               boolean NOT NULL,
    detector                boolean NOT NULL,
    threshold               double precision,
    n                       integer NOT NULL,
    collisions              integer,
    collision_rate          double precision,
    collision_ci_low        double precision,
    collision_ci_high       double precision,
    near_misses             integer,
    near_miss_rate          double precision,
    near_miss_ci_low        double precision,
    near_miss_ci_high       double precision,
    detections              integer,
    detection_rate          double precision,
    detection_ci_low        double precision,
    detection_ci_high       double precision,
    false_alarms            integer,
    false_alarm_rate        double precision,
    false_alarm_ci_low      double precision,
    false_alarm_ci_high     double precision,
    detect_delay_median     double precision,
    detect_delay_p90        double precision,
    colreg_violations_mean  double precision,
    min_range_mean          double precision,
    max_xte_mean            double precision,
    avoid_active_s_mean     double precision,
    PRIMARY KEY (experiment_id, cond_index)
);

CREATE TABLE sim_cache (
    cache_key     text PRIMARY KEY,
    kind          text NOT NULL,                -- simulate | curve
    params        jsonb NOT NULL,
    code_version  text NOT NULL,
    path          text NOT NULL,                -- store 안 gzip 파일
    bytes         integer NOT NULL,
    hits          integer NOT NULL DEFAULT 0,
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_hit_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sim_cache_lru ON sim_cache (last_hit_at);
