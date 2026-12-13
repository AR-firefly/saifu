-- 赛赋 Java 后端：建库建表脚本
-- 用法：在 Navicat / MySQL Workbench / IDEA 的数据库面板里执行本文件，
--       或者命令行：mysql -uroot -proot < init.sql

-- 1. 建库（专用库，不跟你课上的 spring 库混在一起）
CREATE DATABASE IF NOT EXISTS saifu
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE saifu;

-- 2. 用户表（登录注册用）
-- 说明：即使不手动建，JPA 的 ddl-auto=update 也会自动建出这张表；
--       这里列出来是为了让你看清表结构长什么样。
CREATE TABLE IF NOT EXISTS users (
  id            BIGINT       NOT NULL AUTO_INCREMENT COMMENT '主键',
  username      VARCHAR(50)  NOT NULL                COMMENT '用户名',
  email         VARCHAR(100) DEFAULT ''              COMMENT '邮箱（可选）',
  password_hash VARCHAR(100) NOT NULL                COMMENT '密码哈希（bcrypt，不存明文）',
  created_at    DATETIME     DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';
