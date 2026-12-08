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
import org.c20.echo.access.SapGuestSession;
import org.c20.echo.access.SapGuestSessionRepository;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.authorization.AuthorizationDecision;
import org.springframework.security.authorization.AuthorizationManager;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.intercept.RequestAuthorizationContext;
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
      SapGuestSessionRepository sapSessions,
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
            "X-Echo-Pending",
            "X-Echo-SAP-Installation",
            "X-Echo-SAP-Bound",
            "Idempotency-Key"));
    apiCors.setExposedHeaders(
        List.of(
            CSRF_HEADER, "X-Echo-Native-Session", "X-Echo-Native-Installation", "X-Echo-Pending"));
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
            new AccessSessionFilter(sessions, sapSessions, clock, origins, cookieName),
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
                    .requestMatchers(HttpMethod.POST, "/api/v1/sap/abuse-reports")
                    .hasRole("HELPER")
                    .requestMatchers(
                        HttpMethod.POST, "/api/v1/sap/admissions", "/api/v1/sap/installations")
                    .permitAll()
                    .requestMatchers("/api/v1/access/session")
                    .hasAnyRole("CALLER", "HELPER", "SUPERVISOR")
                    .requestMatchers("/api/v1/profiles/**")
                    .access(registeredActor())
                    .requestMatchers(
                        HttpMethod.GET,
                        "/api/v1/listening/categories",
                        "/api/v1/listening/requests/current")
                    .access(callerRoute())
                    .requestMatchers(HttpMethod.POST, "/api/v1/listening/requests")
                    .access(callerRoute())
                    .requestMatchers(HttpMethod.DELETE, "/api/v1/listening/requests/*")
                    .access(callerRoute())
                    .requestMatchers(HttpMethod.GET, "/api/v1/listening/requests/*")
                    .access(requestReader())
                    .requestMatchers("/api/v1/listening/**")
                    .access(registeredActor("ROLE_CALLER"))
                    .requestMatchers("/api/v1/helpers/me/**")
                    .access(registeredActor("ROLE_HELPER"))
                    .requestMatchers("/api/v1/helpers/**")
                    .access(registeredActor("ROLE_SUPERVISOR"))
                    .requestMatchers("/api/v1/matching/**")
                    .access(registeredActor("ROLE_HELPER"))
                    .requestMatchers("/api/v1/supervisor/**")
                    .access(registeredActor("ROLE_SUPERVISOR"))
                    .requestMatchers("/api/v1/escalations/assignments/me")
                    .access(registeredActor("ROLE_SUPERVISOR"))
                    .requestMatchers("/api/v1/escalations/**")
                    .access(registeredActor("ROLE_HELPER", "ROLE_SUPERVISOR"))
                    .requestMatchers("/api/v1/fallback-reports/**")
                    .access(registeredActor("ROLE_HELPER", "ROLE_SUPERVISOR"))
                    .requestMatchers(HttpMethod.GET, "/ws/signaling")
                    .access(sessionParticipantRoute())
                    .requestMatchers(HttpMethod.POST, "/api/v1/sessions/*/turn-credentials")
                    .access(sessionParticipantRoute())
                    .requestMatchers(HttpMethod.GET, "/api/v1/sessions/*")
                    .access(sessionParticipantRoute())
                    .requestMatchers(HttpMethod.DELETE, "/api/v1/sessions/*")
                    .access(sessionParticipantRoute())
                    .requestMatchers("/api/v1/sessions/**")
                    .access(registeredActor("ROLE_CALLER", "ROLE_HELPER"))
                    .requestMatchers("/api/v1/notifications/**")
                    .access(registeredActor())
                    .requestMatchers("/api/v1/**")
                    .access(registeredActor())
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
      return accountId == null ? sessionId.toString() : accountId.toString();
    }
  }

  private static AuthorizationManager<RequestAuthorizationContext> registeredActor(
      String... allowedRoles) {
    return (authentication, context) -> {
      Authentication actor = authentication.get();
      if (actor == null || !(actor.getPrincipal() instanceof SessionPrincipal principal)) {
        return new AuthorizationDecision(false);
      }
      List<String> roles =
          allowedRoles.length == 0
              ? List.of("ROLE_CALLER", "ROLE_HELPER", "ROLE_SUPERVISOR")
              : List.of(allowedRoles);
      boolean registered =
          principal.accountId() != null
              && "ORDINARY".equals(principal.mode())
              && actor.getAuthorities().stream()
                  .anyMatch(authority -> roles.contains(authority.getAuthority()));
      return new AuthorizationDecision(registered);
    };
  }

  private static AuthorizationManager<RequestAuthorizationContext> callerRoute() {
    return (authentication, context) -> {
      Authentication actor = authentication.get();
      if (actor == null || !(actor.getPrincipal() instanceof SessionPrincipal principal)) {
        return new AuthorizationDecision(false);
      }
      boolean registered =
          principal.accountId() != null
              && "ORDINARY".equals(principal.mode())
              && "CALLER".equals(principal.role());
      boolean sapGuest =
          principal.accountId() == null
              && principal.sessionId() != null
              && "SAP_GUEST".equals(principal.mode())
              && "CALLER".equals(principal.role());
      return new AuthorizationDecision(registered || sapGuest);
    };
  }

  private static AuthorizationManager<RequestAuthorizationContext> requestReader() {
    return (authentication, context) -> {
      Authentication actor = authentication.get();
      if (actor == null || !(actor.getPrincipal() instanceof SessionPrincipal principal)) {
        return new AuthorizationDecision(false);
      }
      boolean caller =
          "CALLER".equals(principal.role())
              && (("ORDINARY".equals(principal.mode()) && principal.accountId() != null)
                  || ("SAP_GUEST".equals(principal.mode()) && principal.accountId() == null));
      boolean helper =
          "HELPER".equals(principal.role())
              && "ORDINARY".equals(principal.mode())
              && principal.accountId() != null;
      return new AuthorizationDecision(caller || helper);
    };
  }

  private static AuthorizationManager<RequestAuthorizationContext> sessionParticipantRoute() {
    return (authentication, context) -> {
      Authentication actor = authentication.get();
      if (actor == null || !(actor.getPrincipal() instanceof SessionPrincipal principal)) {
        return new AuthorizationDecision(false);
      }
      boolean caller =
          "CALLER".equals(principal.role())
              && (("ORDINARY".equals(principal.mode()) && principal.accountId() != null)
                  || ("SAP_GUEST".equals(principal.mode()) && principal.accountId() == null));
      boolean helper =
          "HELPER".equals(principal.role())
              && "ORDINARY".equals(principal.mode())
              && principal.accountId() != null;
      return new AuthorizationDecision(caller || helper);
    };
  }

  private static final class AccessSessionFilter extends OncePerRequestFilter {
    private final AuthenticatedSessionRepository sessions;
    private final SapGuestSessionRepository sapSessions;
    private final Clock clock;
    private final ClientOrigins origins;
    private final String cookieName;

    private AccessSessionFilter(
        AuthenticatedSessionRepository sessions,
        SapGuestSessionRepository sapSessions,
        Clock clock,
        ClientOrigins origins,
        String cookieName) {
      this.sessions = sessions;
      this.sapSessions = sapSessions;
      this.clock = clock;
      this.origins = origins;
      this.cookieName = cookieName;
    }

    @Override
    protected boolean shouldNotFilterAsyncDispatch() {
      return false;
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
      SapGuestSession sapSession =
          session == null
              ? sapSessions
                  .findByTokenDigestAndRevokedAtIsNullAndExpiresAtAfter(
                      AccessService.digest(token), clock.instant())
                  .orElse(null)
              : null;
      if (session == null && sapSession == null) {
        chain.doFilter(request, response);
        return;
      }
      String sessionCsrfToken =
          session == null ? sapSession.getCsrfToken() : session.getCsrfToken();
      if (unsafe && !isPublicAccessRequest(request)) {
        String csrfToken = request.getHeader(CSRF_HEADER);
        if (csrfToken == null || !MessageDigestSupport.equal(sessionCsrfToken, csrfToken)) {
          writeError(response, HttpServletResponse.SC_FORBIDDEN, "ORIGIN_OR_CSRF_REJECTED");
          return;
        }
      }
      SessionPrincipal principal =
          session == null
              ? new SessionPrincipal(null, sapSession.getId(), "CALLER", "SAP_GUEST")
              : new SessionPrincipal(
                  session.getAccountId(), session.getId(), session.getRole(), session.getMode());
      String role = session == null ? "CALLER" : session.getRole();
      UsernamePasswordAuthenticationToken authentication =
          new UsernamePasswordAuthenticationToken(
              principal, null, List.of(new SimpleGrantedAuthority("ROLE_" + role)));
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
              || "/api/v1/sap/admissions".equals(request.getRequestURI())
              || "/api/v1/sap/installations".equals(request.getRequestURI()));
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
