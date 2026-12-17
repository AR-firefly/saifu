# ============================================================
# 赛赋 Java 后端（Spring Boot 2.7.18 + JDK 8）
# Render 部署用 Dockerfile：多阶段构建，产物是一个可执行 jar。
# ============================================================

# ── 构建阶段：Maven + JDK 8 ──
FROM maven:3.9-eclipse-temurin-8 AS build
WORKDIR /app

# 先只拷 pom.xml 拉依赖，利用 Docker 层缓存（依赖没变就不会重新下载）
COPY pom.xml .
RUN mvn -B dependency:go-offline

# 再拷源码打包
COPY src ./src
RUN mvn -B -DskipTests package

# ── 运行阶段：只带 JRE，镜像更小 ──
FROM eclipse-temurin:8-jre
WORKDIR /app

# 产物 jar 名 = <artifactId>-<version>.jar（见 pom.xml）；若改 version 需同步此处
COPY --from=build /app/target/backend-java-0.0.1-SNAPSHOT.jar app.jar

EXPOSE 8080

# 激活 prod profile：数据库连接串 / 账号 / JWT 密钥全部从环境变量读取
ENTRYPOINT ["sh", "-c", "java -jar app.jar --spring.profiles.active=prod"]
