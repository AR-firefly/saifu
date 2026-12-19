package com.saifu.controller;

import com.saifu.dto.ProfileRequest;
import com.saifu.service.ProfileService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

/**
 * 画像云存储接口（任务 3）：
 *   GET /api/profile — 读当前用户画像（Authorization 头带 token）
 *   PUT /api/profile — 存当前用户画像（整份 JSON 覆盖）
 */
@RestController
@RequestMapping("/api/profile")
public class ProfileController {

    private final ProfileService profileService;

    public ProfileController(ProfileService profileService) {
        this.profileService = profileService;
    }

    @GetMapping
    public Map<String, Object> get(@RequestHeader(value = "Authorization", required = false) String auth) {
        return profileService.get(auth);
    }

    @GetMapping("/identity")
    public Map<String, Object> identity(@RequestHeader(value = "Authorization", required = false) String auth) {
        return profileService.identity(auth);
    }

    @PutMapping
    public Map<String, Object> save(@RequestHeader(value = "Authorization", required = false) String auth,
                                    @RequestBody ProfileRequest req) {
        return profileService.save(auth, req);
    }
}
