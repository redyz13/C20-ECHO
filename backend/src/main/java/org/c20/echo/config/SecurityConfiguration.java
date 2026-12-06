package org.c20.echo.config;

import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Clock;
import java.util.List;
import java.util.UUID;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

@Configuration(proxyBeanMethods = false)
public class SecurityConfiguration {
  public static String requireActor() {
    Authentication authentication = requireAuthenticated();
    String actor = authentication.getName();
    if (actor == null || actor.isBlank()) {
      throw new AccessDeniedException("Authenticated actor is required");
    }
    return actor;
  }

  public static void requireAnyAuthority(String... authorities) {
    Authentication authentication = requireAuthenticated();
    boolean authorized =
        authentication.getAuthorities().stream()
            .anyMatch(granted -> List.of(authorities).contains(granted.getAuthority()));
    if (!authorized) {
      throw new AccessDeniedException("Actor is not authorized for this operation");
    }
  }

  private static Authentication requireAuthenticated() {
    Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
    if (authentication == null
        || !authentication.isAuthenticated()
        || authentication instanceof AnonymousAuthenticationToken) {
      throw new AccessDeniedException("Authenticated actor is required");
    }
    return authentication;
  }

  @Bean
  SecurityFilterChain bootstrapSecurity(HttpSecurity http, ClientOrigins origins) throws Exception {
    CorsConfiguration cors = new CorsConfiguration();
    cors.setAllowedOrigins(origins.allowedOrigins());
    cors.setAllowedMethods(List.of(HttpMethod.GET.name()));
    cors.setAllowedHeaders(List.of("Accept", "Content-Type"));
    UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
    source.registerCorsConfiguration("/actuator/health", cors);
    CorsConfiguration apiCors = new CorsConfiguration();
    apiCors.setAllowedOrigins(origins.allowedOrigins());
    apiCors.setAllowedMethods(
        List.of(
            HttpMethod.GET.name(),
            HttpMethod.POST.name(),
            HttpMethod.PATCH.name(),
            HttpMethod.PUT.name(),
            HttpMethod.DELETE.name()));
    apiCors.setAllowedHeaders(List.of("Accept", "Authorization", "Content-Type"));
    source.registerCorsConfiguration("/api/v1/**", apiCors);

    return http.cors(configurer -> configurer.configurationSource(source))
        .csrf(AbstractHttpConfigurer::disable)
        .httpBasic(AbstractHttpConfigurer::disable)
        .formLogin(AbstractHttpConfigurer::disable)
        .logout(AbstractHttpConfigurer::disable)
        .requestCache(AbstractHttpConfigurer::disable)
        .sessionManagement(
            sessions -> sessions.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
        .authorizeHttpRequests(
            requests ->
                requests
                    .requestMatchers(HttpMethod.GET, "/actuator/health")
                    .permitAll()
                    .requestMatchers(HttpMethod.GET, "/api/v1/access/information")
                    .permitAll()
                    .requestMatchers(HttpMethod.POST, "/api/v1/access/ordinary")
                    .permitAll()
                    .requestMatchers(HttpMethod.POST, "/api/v1/access/parental-authorization")
                    .permitAll()
                    .requestMatchers(HttpMethod.POST, "/api/v1/sap/admissions")
                    .permitAll()
                    .requestMatchers("/api/v1/**")
                    .authenticated()
                    .anyRequest()
                    .denyAll())
        .exceptionHandling(
            exceptions ->
                exceptions
                    .authenticationEntryPoint(
                        (request, response, failure) -> {
                          boolean apiRequest = request.getRequestURI().startsWith("/api/v1/");
                          writeError(
                              response,
                              apiRequest
                                  ? HttpServletResponse.SC_UNAUTHORIZED
                                  : HttpServletResponse.SC_FORBIDDEN,
                              apiRequest ? "AUTHENTICATION_REQUIRED" : "ACCESS_DENIED");
                        })
                    .accessDeniedHandler(
                        (request, response, failure) ->
                            writeError(
                                response, HttpServletResponse.SC_FORBIDDEN, "ACCESS_DENIED")))
        .build();
  }

  private static void writeError(HttpServletResponse response, int status, String code)
      throws IOException {
    response.setStatus(status);
    response.setContentType(MediaType.APPLICATION_JSON_VALUE);
    response.setCharacterEncoding("UTF-8");
    response
        .getWriter()
        .write("{\"code\":\"" + code + "\",\"correlationId\":\"" + UUID.randomUUID() + "\"}");
  }

  @Bean
  Clock applicationClock() {
    return Clock.systemUTC();
  }

  public record ErrorResponse(String code, String correlationId) {}
}
