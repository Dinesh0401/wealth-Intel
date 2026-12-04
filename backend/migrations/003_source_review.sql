-- Source registration and approval are separate operations.
-- Fail closed if any pre-existing approval lacks documented evidence.
ALTER TABLE sources ADD COLUMN review_reference varchar(500);
ALTER TABLE sources ADD COLUMN reviewed_at timestamptz;
ALTER TABLE sources ADD CONSTRAINT source_approval_evidence CHECK (
 (rights_status='pending' AND review_reference IS NULL AND reviewed_at IS NULL)
 OR (rights_status IN ('approved','blocked') AND review_reference IS NOT NULL AND length(trim(review_reference))>0 AND reviewed_at IS NOT NULL)
);
