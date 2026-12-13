package com.saifu;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * 赛赋 Java 后端启动类。
 *
 * 你课上学 Spring 时可能见过老式 XML 配置或手动 new 对象；
 * Spring Boot 只要这一个带 @SpringBootApplication 注解的类，
 * 运行 main 方法，整个后端就跑起来了（内置 Tomcat 服务器）。
 */
@SpringBootApplication
public class SaifuApplication {

    public static void main(String[] args) {
        SpringApplication.run(SaifuApplication.class, args);
    }
}
