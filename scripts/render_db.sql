-- CREATE DATABASE commits independently. A failed reconnect can leave an empty database.
\set ON_ERROR_STOP on
SELECT NOT EXISTS (SELECT FROM pg_database WHERE datname = 'tomato_live') AS needs_create,
       current_database() <> 'tomato_live' AS needs_connect
\gset
\if :needs_create
CREATE DATABASE tomato_live;
\endif
\if :needs_connect
\echo Reconnecting as the instance owner. If prompted, enter the SAME owner password.
\connect tomato_live
\endif

BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT FROM pg_database
        WHERE datname = current_database() AND datname = 'tomato_live'
          AND pg_get_userbyid(datdba) = current_user
    ) OR EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public') THEN
        RAISE EXCEPTION 'Expected an empty tomato_live database owned by the current user';
    END IF;
END $$;

-- An existing login is a conflict. Never reset its password on a retry.
CREATE ROLE tomato_live_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\echo Now choose a NEW password for tomato_live_app and confirm it.
\password tomato_live_app
REVOKE CONNECT ON DATABASE tomato_live FROM PUBLIC;
GRANT CONNECT ON DATABASE tomato_live TO tomato_live_app;
GRANT USAGE, CREATE ON SCHEMA public TO tomato_live_app;
COMMIT;
\echo Tomato Live database and login ready.
