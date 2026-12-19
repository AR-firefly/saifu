package com.saifu.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.saifu.dto.ProfileRequest;
import com.saifu.entity.User;
import com.saifu.entity.UserProfile;
import com.saifu.exception.BizException;
import com.saifu.repository.UserProfileRepository;
import com.saifu.repository.UserRepository;
import com.saifu.util.JwtUtil;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;

/**
 * 画像云存储（任务 3）：整份画像 JSON 存 profile_json，字段变化不改表结构。
 * 读取：按 token 解析出用户 → 查 profile_json → 反序列化返回。
 * 保存：整份覆盖（upsert）。
 */
@Service
public class ProfileService {

    private final UserProfileRepository userProfileRepository;
    private final UserRepository userRepository;
    private final JwtUtil jwtUtil;
    private final ObjectMapper objectMapper;

    public ProfileService(UserProfileRepository userProfileRepository,
                          UserRepository userRepository,
                          JwtUtil jwtUtil,
                          ObjectMapper objectMapper) {
        this.userProfileRepository = userProfileRepository;
        this.userRepository = userRepository;
        this.jwtUtil = jwtUtil;
        this.objectMapper = objectMapper;
    }

    /** 从 Authorization 头解析出当前用户；无 token / 无效 / 用户不存在都抛业务异常 */
    private User requireUser(String authHeader) {
        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            throw new BizException("未登录或登录已过期");
        }
        String token = authHeader.substring("Bearer ".length()).trim();
        String username;
        try {
            username = jwtUtil.parseUsername(token);
        } catch (Exception e) {
            throw new BizException("未登录或登录已过期");
        }
        return userRepository.findByUsername(username)
                .orElseThrow(() -> new BizException("用户不存在"));
    }

    /** 给匹配服务返回已经验证的账号标识。 */
    public Map<String, Object> identity(String authHeader) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("success", true);
        body.put("user_id", requireUser(authHeader).getId());
        return body;
    }

    /** 读取画像：没填过返回 profile=null */
    public Map<String, Object> get(String authHeader) {
        User user = requireUser(authHeader);
        Map<String, Object> profile = null;
        Optional<UserProfile> opt = userProfileRepository.findByUserId(user.getId());
        if (opt.isPresent() && opt.get().getProfileJson() != null) {
            profile = parseJson(opt.get().getProfileJson());
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("success", true);
        body.put("profile", profile);
        return body;
    }

    /** 保存画像：整份覆盖（upsert），返回 {success:true} */
    public Map<String, Object> save(String authHeader, ProfileRequest req) {
        User user = requireUser(authHeader);
        if (req.getProfile() == null) {
            throw new BizException("画像内容不能为空");
        }
        UserProfile up = userProfileRepository.findByUserId(user.getId())
                .orElseGet(UserProfile::new);
        up.setUserId(user.getId());
        up.setProfileJson(toJson(req.getProfile()));
        up.setUpdatedAt(LocalDateTime.now());
        userProfileRepository.save(up);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("success", true);
        return body;
    }

    private String toJson(Map<String, Object> map) {
        try {
            return objectMapper.writeValueAsString(map);
        } catch (Exception e) {
            throw new BizException("画像保存失败");
        }
    }

    private Map<String, Object> parseJson(String json) {
        try {
            return objectMapper.readValue(json, new TypeReference<Map<String, Object>>() {});
        } catch (Exception e) {
            return null;
        }
    }
}
