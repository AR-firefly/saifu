package com.saifu.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * 开发阶段全放开跨域，前端（非 8080 端口）才能调 Java 接口。
 * 注意：不调 allowCredentials(true)——前端 token 走 Authorization 头、不带 cookie，
 * 而 allowCredentials(true) 与 allowedOrigins("*") 同时存在会直接报错。
 */
@Configuration
public class CorsConfig implements WebMvcConfigurer {

    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/**")
                .allowedOrigins("*")
                .allowedMethods("GET", "POST", "PUT", "DELETE", "OPTIONS")
                .allowedHeaders("*");
    }
}
