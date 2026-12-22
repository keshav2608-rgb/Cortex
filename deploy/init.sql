\getenv app_password CORTEX_PASSWORD
\getenv runtime_password CORTEX_RUNTIME_PASSWORD
CREATE ROLE cortex_app LOGIN PASSWORD :'app_password';
CREATE ROLE cortex_runtime LOGIN PASSWORD :'runtime_password';
GRANT CONNECT ON DATABASE cortex TO cortex_app;
GRANT USAGE, CREATE ON SCHEMA public TO cortex_app;
GRANT CONNECT ON DATABASE cortex TO cortex_runtime;
GRANT USAGE ON SCHEMA public TO cortex_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE cortex_app IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO cortex_runtime;
