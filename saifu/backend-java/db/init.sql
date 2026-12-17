-- 留档：本文件只用于记录表结构，不手动执行。
-- 表由 Spring Data JPA 的 ddl-auto=update 自动创建/更新，
-- 避免与实体字段定义不一致导致启动时改表失败。

-- users 表（对应 entity.User）
CREATE TABLE IF NOT EXISTS users (
    id            BIGINT       NOT NULL AUTO_INCREMENT,
    username      VARCHAR(50)  NOT NULL,
    email         VARCHAR(120) NULL,
    password_hash VARCHAR(100) NOT NULL,
    created_at    DATETIME     NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- user_profiles 表（对应 entity.UserProfile，任务 3 画像云存储用）
CREATE TABLE IF NOT EXISTS user_profiles (
    id           BIGINT   NOT NULL AUTO_INCREMENT,
    user_id      BIGINT   NOT NULL,
    profile_json TEXT     NULL,
    updated_at   DATETIME NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_user_profiles_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
