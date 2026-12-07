package org.c20.echo.config;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.security.Principal;
import java.time.Clock;
import java.util.List;
import java.util.UUID;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.AnonymousAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;
import org.springframework.web.filter.OncePerRequestFilter;

@Configuration(proxyBeanMethods = false)
public class SecurityConfiguration {
  private static final String CSRF_HEADER = "X-Echo-CSRF";

  public static String requireActor() {
    Authentication authentication = requireAuthenticated();
    String actor = authentication.getName();
    if (actor == null || actor.isBlank()) {
      throw new AccessDeniedException("Authenticated actor is required");
    }
    return actor;
  }

  public static SessionPrincipal currentSession() {
    Authentication authentication = requireAuthenticated();
    if (authentication.getPrincipal() instanceof SessionPrincipal principal) {
      return principal;
    }
    throw new AccessDeniedException("Authenticated access session is required");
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
  SecurityFilterChain accessSecurity(
      HttpSecurity http,
      ClientOrigins origins,
      AuthenticatedSessionRepository sessions,
      Clock clock,
      @Value("${server.servlet.session.cookie.name:}") String configuredCookieName)
      throws Exception {
    String cookieName =
        configuredCookieName.isBlank() ? "__Host-echo-session" : configuredCookieName;
    CorsConfiguration healthCors = new CorsConfiguration();
    healthCors.setAllowedOrigins(origins.allowedOrigins());
    healthCors.setAllowedMethods(List.of(HttpMethod.GET.name()));
    healthCors.setAllowedHeaders(List.of("Accept"));
    healthCors.setAllowCredentials(false);
    UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
    source.registerCorsConfiguration("/actuator/health", healthCors);

    CorsConfiguration apiCors = new CorsConfiguration();
    apiCors.setAllowedOrigins(origins.allowedOrigins());
    apiCors.setAllowedMethods(
        List.of(
            HttpMethod.GET.name(),
            HttpMethod.POST.name(),
            HttpMethod.PATCH.name(),
            HttpMethod.PUT.name(),
            HttpMethod.DELETE.name()));
    apiCors.setAllowedHeaders(
        List.of(
            "Accept",
            "Authorization",
            "Content-Type",
            CSRF_HEADER,
            "X-Echo-Native",
            "X-Echo-Pending"));
    apiCors.setExposedHeaders(List.of(CSRF_HEADER, "X-Echo-Native-Session", "X-Echo-Pending"));
    apiCors.setAllowCredentials(true);
    source.registerCorsConfiguration("/api/v1/**", apiCors);

    return http.cors(configurer -> configurer.configurationSource(source))
        .csrf(AbstractHttpConfigurer::disable)
        .httpBasic(AbstractHttpConfigurer::disable)
        .formLogin(AbstractHttpConfigurer::disable)
        .logout(AbstractHttpConfigurer::disable)
        .requestCache(AbstractHttpConfigurer::disable)
        .sessionManagement(
            sessionsConfig -> sessionsConfig.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
        .addFilterBefore(
            new AccessSessionFilter(sessions, clock, origins, cookieName),
            AnonymousAuthenticationFilter.class)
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
                    .requestMatchers("/api/v1/access/session")
                    .hasAnyRole("CALLER", "HELPER", "SUPERVISOR")
                    .requestMatchers("/api/v1/profiles/**")
                    .hasAnyRole("CALLER", "HELPER", "SUPERVISOR")
                    .requestMatchers("/api/v1/listening/**")
                    .hasRole("CALLER")
                    .requestMatchers("/api/v1/helpers/me/**")
                    .hasRole("HELPER")
                    .requestMatchers("/api/v1/helpers/**")
                    .hasRole("SUPERVISOR")
                    .requestMatchers("/api/v1/matching/**")
                    .hasRole("HELPER")
                    .requestMatchers("/api/v1/supervisor/**")
                    .hasRole("SUPERVISOR")
                    .requestMatchers("/api/v1/escalations/assignments/me")
                    .hasRole("SUPERVISOR")
                    .requestMatchers("/api/v1/escalations/**")
                    .hasAnyRole("HELPER", "SUPERVISOR")
                    .requestMatchers("/api/v1/fallback-reports/**")
                    .hasAnyRole("HELPER", "SUPERVISOR")
                    .requestMatchers("/api/v1/sessions/**")
                    .hasAnyRole("CALLER", "HELPER")
                    .requestMatchers("/api/v1/notifications/**")
                    .hasAnyRole("CALLER", "HELPER", "SUPERVISOR")
                    .requestMatchers("/api/v1/**")
                    .authenticated()
                    .anyRequest()
                    .denyAll())
        .exceptionHandling(
            exceptions ->
                exceptions
                    .authenticationEntryPoint(
                        (request, response, failure) -> {
                          String requestPath = request.getRequestURI();
                          boolean deniedEndpoint =
                              requestPath.startsWith("/actuator/")
                                  || requestPath.startsWith("/ws/");
                          writeError(
                              response,
                              deniedEndpoint
                                  ? HttpServletResponse.SC_FORBIDDEN
                                  : HttpServletResponse.SC_UNAUTHORIZED,
                              deniedEndpoint ? "ACCESS_DENIED" : "AUTHENTICATION_REQUIRED");
                        })
                    .accessDeniedHandler(
                        (request, response, failure) ->
                            writeError(
                                response, HttpServletResponse.SC_FORBIDDEN, "ACCESS_DENIED")))
        .build();
  }

  @Bean
  Clock applicationClock() {
    return Clock.systemUTC();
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

  public record ErrorResponse(String code, String correlationId) {}

  public record SessionPrincipal(UUID accountId, UUID sessionId, String role, String mode)
      implements Principal {
    @Override
    public String getName() {
      return accountId.toString();
    }
  }

  private static final class AccessSessionFilter extends OncePerRequestFilter {
    private final AuthenticatedSessionRepository sessions;
    private final Clock clock;
    private final ClientOrigins origins;
    private final String cookieName;

    private AccessSessionFilter(
        AuthenticatedSessionRepository sessions,
        Clock clock,
        ClientOrigins origins,
        String cookieName) {
      this.sessions = sessions;
      this.clock = clock;
      this.origins = origins;
      this.cookieName = cookieName;
    }

    @Override
    protected void doFilterInternal(
        HttpServletRequest request, HttpServletResponse response, FilterChain chain)
        throws ServletException, IOException {
      String origin = request.getHeader("Origin");
      String authorization = request.getHeader("Authorization");
      boolean bearer = authorization != null && authorization.startsWith("Bearer ");
      String token =
          bearer ? authorization.substring("Bearer ".length()) : cookieValue(request, cookieName);
      boolean unsafe = isUnsafe(request.getMethod());
      boolean nativeRequest = origin == null && "true".equals(request.getHeader("X-Echo-Native"));
      if (unsafe
          && ((origin != null && !origins.allowedOrigins().contains(origin))
              || (token != null && !bearer && origin == null && !nativeRequest))) {
        writeError(response, HttpServletResponse.SC_FORBIDDEN, "ORIGIN_OR_CSRF_REJECTED");
        return;
      }
      if (token == null || token.isBlank()) {
        chain.doFilter(request, response);
        return;
      }
      AuthenticatedSession session =
          sessions
              .findByTokenDigestAndRevokedAtIsNullAndExpiresAtAfter(
                  AccessService.digest(token), clock.instant())
              .orElse(null);
      if (session == null) {
        chain.doFilter(request, response);
        return;
      }
      if (unsafe && !isPublicAccessRequest(request)) {
        String csrfToken = request.getHeader(CSRF_HEADER);
        if (csrfToken == null || !MessageDigestSupport.equal(session.getCsrfToken(), csrfToken)) {
          writeError(response, HttpServletResponse.SC_FORBIDDEN, "ORIGIN_OR_CSRF_REJECTED");
          return;
        }
      }
      SessionPrincipal principal =
          new SessionPrincipal(
              session.getAccountId(), session.getId(), session.getRole(), session.getMode());
      UsernamePasswordAuthenticationToken authentication =
          new UsernamePasswordAuthenticationToken(
              principal, null, List.of(new SimpleGrantedAuthority("ROLE_" + session.getRole())));
      SecurityContextHolder.getContext().setAuthentication(authentication);
      chain.doFilter(request, response);
    }

    private static String cookieValue(HttpServletRequest request, String cookieName) {
      Cookie[] cookies = request.getCookies();
      if (cookies != null) {
        for (Cookie cookie : cookies) {
          if (cookieName.equals(cookie.getName())) {
            return cookie.getValue();
          }
        }
      }
      return null;
    }

    private static boolean isUnsafe(String method) {
      return !(HttpMethod.GET.matches(method)
          || HttpMethod.HEAD.matches(method)
          || HttpMethod.OPTIONS.matches(method));
    }

    private static boolean isPublicAccessRequest(HttpServletRequest request) {
      return HttpMethod.POST.matches(request.getMethod())
          && ("/api/v1/access/ordinary".equals(request.getRequestURI())
              || "/api/v1/access/parental-authorization".equals(request.getRequestURI())
              || "/api/v1/sap/admissions".equals(request.getRequestURI()));
    }
  }

  private static final class MessageDigestSupport {
    private static boolean equal(String expected, String supplied) {
      return expected != null
          && supplied != null
          && java.security.MessageDigest.isEqual(
              expected.getBytes(java.nio.charset.StandardCharsets.UTF_8),
              supplied.getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }
  }
}
