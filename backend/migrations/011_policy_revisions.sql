CREATE TABLE policy_revisions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_code text NOT NULL REFERENCES policy_documents(code),
    edition text NOT NULL,
    section text NOT NULL,
    topic text NOT NULL CHECK (topic IN ('hours', 'ticket', 'entry')),
    audience text NOT NULL CHECK (audience IN ('general', 'student', 'member')),
    effective_from date NOT NULL,
    effective_to date,
    excerpt text NOT NULL,
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'published')),
    publisher text,
    published_at timestamptz,
    UNIQUE (document_code, edition, section),
    CHECK (effective_to IS NULL OR effective_to > effective_from),
    CHECK ((state='published')=(published_at IS NOT NULL AND publisher IS NOT NULL))
);
CREATE INDEX policy_eligible ON policy_revisions(document_code, topic, audience, effective_from)
WHERE state = 'published';
