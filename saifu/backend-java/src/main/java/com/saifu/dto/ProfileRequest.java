package com.saifu.dto;

import java.util.Map;

/**
 * 画像保存请求体：{ "profile": { ...整份画像 JSON... } }。
 * profile 用 Map 整份接收，前端以后加/删画像字段，后端都不用改。
 */
public class ProfileRequest {

    private Map<String, Object> profile;

    public Map<String, Object> getProfile() {
        return profile;
    }

    public void setProfile(Map<String, Object> profile) {
        this.profile = profile;
    }
}
