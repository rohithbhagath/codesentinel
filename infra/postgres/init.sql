-- PostgreSQL initialization script
-- Runs on first container startup

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Set timezone
SET timezone = 'UTC';

-- Grant privileges (postgres user already owns the db)
GRANT ALL PRIVILEGES ON DATABASE codesentinel TO codesentinel;
