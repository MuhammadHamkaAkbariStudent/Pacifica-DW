-- ============================================================================
-- 90_roles.sql
-- Konfigurasi RBAC (Least Privilege) untuk 4 role teknis:
--   1. role_dba          : administrasi penuh database dw_project & pemilik objek
--   2. role_etl_pipeline : baca/tulis + TRUNCATE + sequence di raw, clean, dw, audit (tanpa DROP/DDL)
--   3. role_data_analyst : hanya SELECT pada dw dan mart
--   4. role_bi_viewer    : hanya SELECT pada mart (dipakai dashboard Streamlit)
--
-- CATATAN KEAMANAN: Berkas ini TIDAK memuat password. Pembuatan role & password
-- dilakukan secara idempotent oleh scripts/init_roles.py menggunakan .env.
-- ============================================================================

-- 1. Kunci akses default PUBLIC pada schema aplikasi & cabut CREATE di public
REVOKE ALL ON SCHEMA raw, clean, dw, mart, audit FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- 2. Tetapkan role_dba sebagai pemilik seluruh schema, tabel, sequence, dan view
--    (termasuk seluruh view di mart agar role_bi_viewer dapat SELECT mart.* tanpa akses ke dw.*)
ALTER SCHEMA raw   OWNER TO role_dba;
ALTER SCHEMA clean OWNER TO role_dba;
ALTER SCHEMA dw    OWNER TO role_dba;
ALTER SCHEMA mart  OWNER TO role_dba;
ALTER SCHEMA audit OWNER TO role_dba;

DO $$
DECLARE
    obj RECORD;
BEGIN
    -- Beri hak penuh database kepada role_dba dan CONNECT sesuai kebutuhan role lain
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
    EXECUTE format('GRANT ALL PRIVILEGES ON DATABASE %I TO role_dba', current_database());
    EXECUTE format('GRANT CONNECT, TEMPORARY ON DATABASE %I TO role_etl_pipeline', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO role_data_analyst', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO role_bi_viewer', current_database());

    -- Pindahkan kepemilikan seluruh tabel di 5 schema ke role_dba
    FOR obj IN
        SELECT schemaname, tablename
        FROM pg_tables
        WHERE schemaname IN ('raw', 'clean', 'dw', 'mart', 'audit')
    LOOP
        EXECUTE format('ALTER TABLE %I.%I OWNER TO role_dba', obj.schemaname, obj.tablename);
    END LOOP;

    -- Pindahkan kepemilikan seluruh sequence di 5 schema ke role_dba
    FOR obj IN
        SELECT schemaname, sequencename
        FROM pg_sequences
        WHERE schemaname IN ('raw', 'clean', 'dw', 'mart', 'audit')
    LOOP
        EXECUTE format('ALTER SEQUENCE %I.%I OWNER TO role_dba', obj.schemaname, obj.sequencename);
    END LOOP;

    -- Pindahkan kepemilikan seluruh view di schema mart ke role_dba
    FOR obj IN
        SELECT schemaname, viewname
        FROM pg_views
        WHERE schemaname = 'mart'
    LOOP
        EXECUTE format('ALTER VIEW %I.%I OWNER TO role_dba', obj.schemaname, obj.viewname);
    END LOOP;
END
$$;

-- 3. Bersihkan grant lama dari 3 role non-DBA agar selalu deterministik & idempotent
REVOKE ALL PRIVILEGES ON ALL TABLES    IN SCHEMA raw, clean, dw, mart, audit FROM role_etl_pipeline, role_data_analyst, role_bi_viewer;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA raw, clean, dw, mart, audit FROM role_etl_pipeline, role_data_analyst, role_bi_viewer;
REVOKE ALL PRIVILEGES ON SCHEMA raw, clean, dw, mart, audit, public          FROM role_etl_pipeline, role_data_analyst, role_bi_viewer;

-- 4. Grant untuk role_dba (akses penuh administrasi)
GRANT ALL PRIVILEGES ON SCHEMA raw, clean, dw, mart, audit TO role_dba;
GRANT ALL PRIVILEGES ON ALL TABLES    IN SCHEMA raw, clean, dw, mart, audit TO role_dba;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA raw, clean, dw, mart, audit TO role_dba;

-- 5. Grant untuk role_etl_pipeline
--    Baca/tulis + TRUNCATE tabel + USAGE/SELECT sequence di raw, clean, dw, audit; TANPA CREATE/DROP/DDL & tanpa mart.
GRANT USAGE ON SCHEMA raw, clean, dw, audit TO role_etl_pipeline;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA raw, clean, dw, audit TO role_etl_pipeline;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA raw, clean, dw, audit TO role_etl_pipeline;

-- 6. Grant untuk role_data_analyst
--    Hanya SELECT pada schema dw dan mart.
GRANT USAGE ON SCHEMA dw, mart TO role_data_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA dw, mart TO role_data_analyst;

-- 7. Grant untuk role_bi_viewer (dipakai Streamlit & manajer)
--    Hanya SELECT pada schema mart saja (tanpa akses ke raw, clean, dw, audit).
GRANT USAGE ON SCHEMA mart TO role_bi_viewer;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO role_bi_viewer;

-- 8. Default privileges untuk objek baru yang dibuat oleh role_dba di masa depan
ALTER DEFAULT PRIVILEGES FOR ROLE role_dba IN SCHEMA raw, clean, dw, audit
    GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO role_etl_pipeline;

ALTER DEFAULT PRIVILEGES FOR ROLE role_dba IN SCHEMA raw, clean, dw, audit
    GRANT USAGE, SELECT ON SEQUENCES TO role_etl_pipeline;

ALTER DEFAULT PRIVILEGES FOR ROLE role_dba IN SCHEMA dw, mart
    GRANT SELECT ON TABLES TO role_data_analyst;

ALTER DEFAULT PRIVILEGES FOR ROLE role_dba IN SCHEMA mart
    GRANT SELECT ON TABLES TO role_bi_viewer;
