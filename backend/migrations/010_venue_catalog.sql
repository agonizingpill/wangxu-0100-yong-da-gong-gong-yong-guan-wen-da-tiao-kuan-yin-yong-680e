CREATE TABLE swim_venues (
    code text PRIMARY KEY,
    label text NOT NULL UNIQUE,
    district text NOT NULL
);
CREATE TABLE venue_aliases (
    venue_code text NOT NULL REFERENCES swim_venues(code),
    alias text NOT NULL,
    PRIMARY KEY (venue_code, alias)
);
CREATE TABLE policy_documents (
    code text PRIMARY KEY,
    venue_code text NOT NULL REFERENCES swim_venues(code),
    title text NOT NULL,
    issuer text NOT NULL,
    priority smallint NOT NULL CHECK (priority BETWEEN 1 AND 5)
);
