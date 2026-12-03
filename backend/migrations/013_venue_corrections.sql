CREATE TABLE venue_corrections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint NOT NULL REFERENCES desk_conversations(id),
    target_turn_id bigint NOT NULL REFERENCES conversation_turns(id),
    wrong_venue_code text NOT NULL REFERENCES swim_venues(code),
    correct_venue_code text NOT NULL REFERENCES swim_venues(code),
    agent_name text NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'failed')),
    snapshot_max_turn_id bigint NOT NULL,
    failure_reason text,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    CHECK (wrong_venue_code <> correct_venue_code),
    CHECK (target_turn_id <= snapshot_max_turn_id)
);
CREATE INDEX venue_corrections_by_session ON venue_corrections(conversation_id, id);
CREATE UNIQUE INDEX venue_corrections_one_open_per_session
    ON venue_corrections(conversation_id) WHERE status = 'pending';

CREATE TABLE turn_reanswers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    turn_id bigint NOT NULL REFERENCES conversation_turns(id),
    correction_id bigint NOT NULL REFERENCES venue_corrections(id),
    venue_code text NOT NULL REFERENCES swim_venues(code),
    topic text NOT NULL CHECK (topic IN ('hours', 'ticket', 'entry')),
    audience text NOT NULL CHECK (audience IN ('general', 'student', 'member')),
    outcome text NOT NULL CHECK (outcome IN ('answered', 'no_evidence', 'conflict')),
    answer text NOT NULL,
    ordinal int NOT NULL CHECK (ordinal > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (turn_id, correction_id)
);
CREATE INDEX turn_reanswers_by_correction ON turn_reanswers(correction_id, ordinal);

CREATE TABLE reanswer_citations (
    reanswer_id bigint NOT NULL REFERENCES turn_reanswers(id),
    revision_id bigint NOT NULL REFERENCES policy_revisions(id),
    ordinal smallint NOT NULL CHECK (ordinal > 0),
    PRIMARY KEY (reanswer_id, ordinal),
    UNIQUE (reanswer_id, revision_id)
);
