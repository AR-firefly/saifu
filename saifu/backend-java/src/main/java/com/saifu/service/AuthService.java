package com.saifu.service;

import com.saifu.dto.LoginRequest;
import com.saifu.dto.RegisterRequest;
import com.saifu.entity.User;
import com.saifu.exception.BizException;
import com.saifu.repository.UserRepository;
import com.saifu.util.JwtUtil;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.Map;

@Service
public class AuthService {

    private final UserRepository userRepository;
    private final JwtUtil jwtUtil;
    private final BCryptPasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    public AuthService(UserRepository userRepository, JwtUtil jwtUtil) {
        this.userRepository = userRepository;
        this.jwtUtil = jwtUtil;
    }

    /** 注册：查重 → bcrypt 哈希落库 → 签发 token（注册即登录） */
    public Map<String, Object> register(RegisterRequest req) {
        if (req.getUsername() == null || req.getUsername().trim().isEmpty()) {
            throw new BizException("用户名不能为空");
        }
        if (req.getPassword() == null || req.getPassword().isEmpty()) {
            throw new BizException("密码不能为空");
        }
        if (userRepository.findByUsername(req.getUsername()).isPresent()) {
            throw new BizException("用户名已存在");
        }
        User user = new User();
        user.setUsername(req.getUsername());
        user.setEmail(req.getEmail());
        user.setPasswordHash(passwordEncoder.encode(req.getPassword()));
        userRepository.save(user);
        return buildAuthResponse(user.getUsername());
    }

    /** 登录：查到 → bcrypt 校验 → 签发 token。不区分「用户不存在/密码错」，避免用户名枚举 */
    public Map<String, Object> login(LoginRequest req) {
        User user = userRepository.findByUsername(req.getUsername())
                .orElseThrow(() -> new BizException("用户名或密码错误"));
        if (!passwordEncoder.matches(req.getPassword(), user.getPasswordHash())) {
            throw new BizException("用户名或密码错误");
        }
        return buildAuthResponse(user.getUsername());
    }

    private Map<String, Object> buildAuthResponse(String username) {
        String token = jwtUtil.generateToken(username);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("success", true);
        body.put("token", token);
        body.put("username", username);
        return body;
    }
}
