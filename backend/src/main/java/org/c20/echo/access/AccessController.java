package org.c20.echo.access;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.UUID;
import java.util.concurrent.CompletionException;
import java.util.concurrent.CompletionStage;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.integrations.MockExternalServicesFactory.ExternalProviderException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/access")
public class AccessController {
  private static final String NATIVE_HEADER = "X-Echo-Native";
  private static final String NATIVE_SESSION_HEADER = "X-Echo-Native-Session";
  private static final String PENDING_HEADER = "X-Echo-Pending";
  private static final String CSRF_HEADER = "X-Echo-CSRF";

  private final AccessService service;
  private final SapAccessService sapService;
  private final String configuredCookieName;

  public AccessController(
      AccessService service,
      SapAccessService sapService,
      @Value("${server.servlet.session.cookie.name:}") String configuredCookieName) {
    this.service = service;
    this.sapService = sapService;
    this.configuredCookieName = configuredCookieName;
  }

  @GetMapping("/information")
  public AccessInformation information() {
    return new AccessInformation(
        14, true, true, AccessService.NOTICE_VERSION, service.supportsDemoIdentities());
  }

  @PostMapping("/ordinary")
  public CompletionStage<ResponseEntity<AccessService.AccessOutcome>> startOrdinaryAccess(
      @Valid @RequestBody OrdinaryAccessRequest request,
      HttpServletRequest servletRequest,
      HttpServletResponse response) {
    return service
        .startOrdinaryAccess(
            request.declaredAgeCategory(),
            request.consentAccepted(),
            request.consentVersion(),
            request.authenticationMethod(),
            request.entityCode(),
            request.demoIdentity())
        .thenApply(result -> writeAccessResult(result, servletRequest, response));
  }

  @PostMapping("/parental-authorization")
  public CompletionStage<ResponseEntity<AccessService.AccessOutcome>> requestParentalAuthorization(
      @Valid @RequestBody ParentalAuthorizationRequest request,
      HttpServletRequest servletRequest,
      HttpServletResponse response) {
    String bindingValue =
        nativeClient(servletRequest)
            ? servletRequest.getHeader(PENDING_HEADER)
            : cookieValue(servletRequest, pendingCookieName());
    return service
        .requestParentalAuthorization(request.accessChallengeId(), bindingValue)
        .thenApply(result -> writeAccessResult(result, servletRequest, response));
  }

  @GetMapping("/session")
  public AccessService.AccessSession getAccessSession(HttpServletResponse response) {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    response.setHeader(
        CSRF_HEADER,
        "SAP_GUEST".equals(principal.mode())
            ? sapService.csrfToken(principal.sessionId())
            : service.csrfToken(principal.sessionId()));
    response.setHeader(HttpHeaders.CACHE_CONTROL, "no-store");
    return "SAP_GUEST".equals(principal.mode())
        ? sapService.session(principal.sessionId())
        : service.session(principal.sessionId());
  }

  @DeleteMapping("/session")
  public ResponseEntity<Void> logout(HttpServletRequest request, HttpServletResponse response) {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if ("SAP_GUEST".equals(principal.mode())) {
      sapService.logout(principal.sessionId());
    } else {
      service.logout(principal.sessionId(), principal.accountId());
    }
    clearCookie(response, sessionCookieName());
    clearCookie(response, pendingCookieName());
    if (nativeClient(request)) {
      response.setHeader(NATIVE_SESSION_HEADER, "");
    }
    return ResponseEntity.noContent().build();
  }

  @ExceptionHandler(IllegalArgumentException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> invalidRequest() {
    return error(HttpStatus.BAD_REQUEST, "INVALID_REQUEST");
  }

  @ExceptionHandler(AccessDeniedException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> forbidden() {
    return error(HttpStatus.FORBIDDEN, "ACCESS_DENIED");
  }

  @ExceptionHandler({
    CompletionException.class,
    java.util.concurrent.TimeoutException.class,
    ExternalProviderException.class,
    VerifiedIdentityService.ProviderVerificationException.class,
    AccessService.EncryptionUnavailableException.class
  })
  public ResponseEntity<SecurityConfiguration.ErrorResponse> providerUnavailable() {
    return error(HttpStatus.SERVICE_UNAVAILABLE, "PROVIDER_UNAVAILABLE");
  }

  private ResponseEntity<AccessService.AccessOutcome> writeAccessResult(
      AccessService.AccessResult result, HttpServletRequest request, HttpServletResponse response) {
    if (result.pendingBinding() != null) {
      setCookie(
          response, pendingCookieName(), result.pendingBinding(), java.time.Duration.ofMinutes(10));
      if (nativeClient(request)) {
        response.setHeader(PENDING_HEADER, result.pendingBinding());
      }
    } else {
      clearCookie(response, pendingCookieName());
    }
    if (result.sessionToken() != null) {
      setCookie(
          response, sessionCookieName(), result.sessionToken(), java.time.Duration.ofHours(8));
      response.setHeader(CSRF_HEADER, result.csrfToken());
      if (nativeClient(request)) {
        response.setHeader(NATIVE_SESSION_HEADER, result.sessionToken());
      }
    }
    return ResponseEntity.ok().header(HttpHeaders.CACHE_CONTROL, "no-store").body(result.outcome());
  }

  private void setCookie(
      HttpServletResponse response, String name, String value, java.time.Duration lifetime) {
    response.addHeader(
        HttpHeaders.SET_COOKIE,
        name
            + "="
            + value
            + "; Path=/; Max-Age="
            + lifetime.toSeconds()
            + "; HttpOnly; Secure; SameSite="
            + sameSite()
            + partitioned());
  }

  private void clearCookie(HttpServletResponse response, String name) {
    response.addHeader(
        HttpHeaders.SET_COOKIE,
        name + "=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=" + sameSite() + partitioned());
  }

  private String sessionCookieName() {
    if (configuredCookieName.isBlank()) {
      return "__Host-echo-session";
    }
    if (!configuredCookieName.matches("[A-Za-z0-9_-]{1,64}")) {
      throw new IllegalStateException("Configured session cookie name is invalid");
    }
    return configuredCookieName;
  }

  private String pendingCookieName() {
    return configuredCookieName.isBlank()
        ? "__Host-echo-pending"
        : sessionCookieName() + "_PENDING";
  }

  private String sameSite() {
    return configuredCookieName.isBlank() ? "Lax" : "None";
  }

  private String partitioned() {
    return configuredCookieName.isBlank() ? "" : "; Partitioned";
  }

  private boolean nativeClient(HttpServletRequest request) {
    return request.getHeader("Origin") == null && "true".equals(request.getHeader(NATIVE_HEADER));
  }

  private static String cookieValue(HttpServletRequest request, String cookieName) {
    jakarta.servlet.http.Cookie[] cookies = request.getCookies();
    if (cookies != null) {
      for (jakarta.servlet.http.Cookie cookie : cookies) {
        if (cookieName.equals(cookie.getName())) {
          return cookie.getValue();
        }
      }
    }
    return null;
  }

  private static ResponseEntity<SecurityConfiguration.ErrorResponse> error(
      HttpStatus status, String code) {
    return ResponseEntity.status(status)
        .body(new SecurityConfiguration.ErrorResponse(code, UUID.randomUUID().toString()));
  }

  public record AccessInformation(
      int minimumAge,
      boolean ageDeclarationRequired,
      boolean parentalAuthorizationRequired,
      String noticeVersion,
      boolean demoIdentitiesEnabled) {}

  public record OrdinaryAccessRequest(
      @NotBlank @Pattern(regexp = "UNDER_14|MINOR|ADULT") String declaredAgeCategory,
      @AssertTrue boolean consentAccepted,
      @NotBlank @Size(max = 40) String consentVersion,
      @NotBlank @Pattern(regexp = "SPID|CIE") String authenticationMethod,
      @Size(min = 1, max = 40) @Pattern(regexp = "[A-Za-z0-9_-]+") String entityCode,
      @Pattern(
              regexp = "CALLER_ADULT|CALLER_MINOR|HELPER_ADULT|SUPERVISOR_ADULT|SUPERVISOR_ADULT_2")
          String demoIdentity) {}

  public record ParentalAuthorizationRequest(@NotNull UUID accessChallengeId) {}
}
