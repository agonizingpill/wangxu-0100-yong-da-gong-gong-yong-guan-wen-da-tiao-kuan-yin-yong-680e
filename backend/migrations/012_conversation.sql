CREATE TABLE desk_conversations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    agent_name text NOT NULL,
    as_of date NOT NULL,
    venue_code text REFERENCES swim_venues(code),
    topic text CHECK (topic IN ('hours', 'ticket', 'entry')),
    audience text CHECK (audience IN ('general', 'student', 'member')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE conversation_turns (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint NOT NULL REFERENCES desk_conversations(id),
    question text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('clarify', 'answered', 'no_evidence', 'conflict')),
    answer text NOT NULL,
    venue_code text REFERENCES swim_venues(code),
    topic text CHECK (topic IN ('hours', 'ticket', 'entry')),
    audience text CHECK (audience IN ('general', 'student', 'member')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversation_turns_by_session ON conversation_turns(conversation_id, id);
CREATE TABLE turn_citations (
    turn_id bigint NOT NULL REFERENCES conversation_turns(id),
    revision_id bigint NOT NULL REFERENCES policy_revisions(id),
    ordinal smallint NOT NULL CHECK (ordinal > 0),
    PRIMARY KEY (turn_id, ordinal),
    UNIQUE (turn_id, revision_id)
);
