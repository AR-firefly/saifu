package com.saifu;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * 赛赋 Saifu - Java 账号体系后端入口。
 * 只负责登录 / 注册 / 画像云存储；竞赛搜索、AI 匹配仍归 Python 后端，两个后端独立。
 */
@SpringBootApplication
public class SaifuApplication {

    public static void main(String[] args) {
        SpringApplication.run(SaifuApplication.class, args);
    }
}
