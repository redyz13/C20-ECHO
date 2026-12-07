package org.c20.echo.access;

import jakarta.servlet.http.Cookie;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/sap")
public class SapAccessController {
  private static final String NATIVE_HEADER = "X-Echo-Native";
  private static final String NATIVE_SESSION_HEADER = "X-Echo-Native-Session";
  private static final String NATIVE_INSTALLATION_HEADER = "X-Echo-Native-Installation";
  private static final String CSRF_HEADER = "X-Echo-CSRF";

  private final SapAccessService service;
  private final String configuredCookieName;

  public SapAccessController(
      SapAccessService service,
      @Value("${server.servlet.session.cookie.name:}") String configuredCookieName) {
    this.service = service;
    this.configuredCookieName = configuredCookieName;
  }

  @PostMapping("/installations")
  public ResponseEntity<Void> prepareInstallation(
      @RequestHeader(value = "X-Echo-SAP-Installation", required = false)
          String nativeInstallationCredential,
      HttpServletRequest request,
      HttpServletResponse response) {
    boolean nativeClient = nativeClient(request);
    String current =
        nativeClient
            ? nativeInstallationCredential
            : cookieValue(request, installationCookieName());
    String issued = service.prepareInstallation(current);
    if (issued != null) {
      if (nativeClient) {
        response.setHeader(NATIVE_INSTALLATION_HEADER, issued);
      } else {
        setCookie(response, installationCookieName(), issued, java.time.Duration.ofDays(3650));
      }
    }
    response.setHeader(HttpHeaders.CACHE_CONTROL, "no-store");
    return ResponseEntity.noContent().build();
  }

  @PostMapping("/admissions")
  public ResponseEntity<GuestAdmissionAcknowledgement> admitGuest(
      @Valid @RequestBody GuestAdmissionRequest request,
      @RequestHeader("Idempotency-Key") UUID idempotencyKey,
      @RequestHeader(value = "X-Echo-SAP-Installation", required = false)
          String nativeInstallationCredential,
      HttpServletRequest servletRequest,
      HttpServletResponse response) {
    boolean nativeClient = nativeClient(servletRequest);
    String installationCredential =
        nativeClient
            ? nativeInstallationCredential
            : cookieValue(servletRequest, installationCookieName());
    if (installationCredential == null
        && "true".equals(servletRequest.getHeader("X-Echo-SAP-Bound"))) {
      throw new SapAccessService.InvalidInstallationCredentialException();
    }
    SapAccessService.AdmissionResult result =
        service.admit(
            request.declaredAgeCategory(),
            request.parentInvolvementProblematic(),
            request.consentAccepted(),
            request.consentVersion(),
            idempotencyKey,
            installationCredential);

    if (result.installationCredential() != null) {
      if (nativeClient) {
        response.setHeader(NATIVE_INSTALLATION_HEADER, result.installationCredential());
      } else {
        setCookie(
            response,
            installationCookieName(),
            result.installationCredential(),
            java.time.Duration.ofDays(3650));
      }
    }
    setCookie(response, sessionCookieName(), result.sessionToken(), java.time.Duration.ofHours(8));
    response.setHeader(CSRF_HEADER, result.csrfToken());
    if (nativeClient) {
      response.setHeader(NATIVE_SESSION_HEADER, result.sessionToken());
    }
    response.setHeader(HttpHeaders.CACHE_CONTROL, "no-store");
    return ResponseEntity.status(HttpStatus.CREATED)
        .body(
            new GuestAdmissionAcknowledgement(result.admissionId(), "ADMITTED", result.session()));
  }

  @ExceptionHandler(IllegalArgumentException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> invalidRequest() {
    return error(HttpStatus.BAD_REQUEST, "INVALID_REQUEST");
  }

  @ExceptionHandler(SapAccessService.AdmissionDeniedException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> admissionDenied() {
    return error(HttpStatus.FORBIDDEN, "SAP_ACCESS_DENIED");
  }

  @ExceptionHandler(SapAccessService.InvalidInstallationCredentialException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> invalidInstallationCredential() {
    return error(HttpStatus.FORBIDDEN, "SAP_INSTALLATION_INVALID");
  }

  @ExceptionHandler(SapAccessService.QuotaExceededException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> quotaExceeded() {
    return error(HttpStatus.TOO_MANY_REQUESTS, "SAP_QUOTA_EXCEEDED");
  }

  @ExceptionHandler(SapAccessService.AdmissionBindingConflictException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> admissionBindingConflict() {
    return error(HttpStatus.CONFLICT, "SAP_ADMISSION_BINDING_CONFLICT");
  }

  @ExceptionHandler(SapAccessService.AdmissionConflictException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> admissionConflict() {
    return error(HttpStatus.CONFLICT, "SAP_ADMISSION_ENDED");
  }

  @ExceptionHandler(AccessDeniedException.class)
  public ResponseEntity<SecurityConfiguration.ErrorResponse> forbidden() {
    return error(HttpStatus.FORBIDDEN, "ACCESS_DENIED");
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

  private String sessionCookieName() {
    if (configuredCookieName.isBlank()) {
      return "__Host-echo-session";
    }
    if (!configuredCookieName.matches("[A-Za-z0-9_-]{1,64}")) {
      throw new IllegalStateException("Configured session cookie name is invalid");
    }
    return configuredCookieName;
  }

  private String installationCookieName() {
    return "echo-sap-installation";
  }

  private String sameSite() {
    return configuredCookieName.isBlank() ? "Lax" : "None";
  }

  private String partitioned() {
    return configuredCookieName.isBlank() ? "" : "; Partitioned";
  }

  private static boolean nativeClient(HttpServletRequest request) {
    return request.getHeader("Origin") == null && "true".equals(request.getHeader(NATIVE_HEADER));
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

  private static ResponseEntity<SecurityConfiguration.ErrorResponse> error(
      HttpStatus status, String code) {
    return ResponseEntity.status(status)
        .body(new SecurityConfiguration.ErrorResponse(code, UUID.randomUUID().toString()));
  }

  public record GuestAdmissionRequest(
      @NotBlank @Pattern(regexp = "AGE_14_TO_17|UNDER_14|ADULT") String declaredAgeCategory,
      boolean parentInvolvementProblematic,
      @AssertTrue boolean consentAccepted,
      @NotBlank @Size(max = 40) String consentVersion) {}

  public record GuestAdmissionAcknowledgement(
      UUID admissionId, String status, AccessService.AccessSession session) {}
}
