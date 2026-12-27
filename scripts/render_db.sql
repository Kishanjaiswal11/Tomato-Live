-- Run once with psql as the Render instance owner. Stop if a name is already in use.
\set ON_ERROR_STOP on
CREATE DATABASE tomato_live;
\connect tomato_live

BEGIN;
CREATE ROLE tomato_live_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\password tomato_live_app
REVOKE CONNECT ON DATABASE tomato_live FROM PUBLIC;
GRANT CONNECT ON DATABASE tomato_live TO tomato_live_app;
GRANT USAGE, CREATE ON SCHEMA public TO tomato_live_app;
COMMIT;
\echo Tomato Live database and login created.
