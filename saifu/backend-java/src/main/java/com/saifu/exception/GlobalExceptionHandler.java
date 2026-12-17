package com.saifu.exception;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 统一异常处理：把业务错误统一成 {success:false, error}，对齐前端 client.js 的判断。
 */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(BizException.class)
    public Map<String, Object> handleBiz(BizException e) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("success", false);
        body.put("error", e.getMessage());
        return body;
    }

    /** 兜底：其他未预期异常，不把堆栈直接抛给前端 */
    @ExceptionHandler(Exception.class)
    public Map<String, Object> handleOther(Exception e) {
        log.error("unexpected error", e);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("success", false);
        body.put("error", "服务器内部错误");
        return body;
    }
}
