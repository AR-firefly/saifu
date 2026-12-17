package com.saifu.exception;

/**
 * 业务异常：message 即要返回给前端的 error 文案（如「用户名已存在」）。
 */
public class BizException extends RuntimeException {

    public BizException(String message) {
        super(message);
    }
}
