package org.c20.echo.profiles;

import com.fasterxml.jackson.annotation.JsonAnySetter;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Size;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/profiles/me")
public class ProfileController {
  private final ProfileService service;
  private final AccountDeletionService deletionService;
  private final String configuredCookieName;

  public ProfileController(
      ProfileService service,
      AccountDeletionService deletionService,
      @Value("${server.servlet.session.cookie.name:}") String configuredCookieName) {
    this.service = service;
    this.deletionService = deletionService;
    this.configuredCookieName = configuredCookieName;
  }

  @DeleteMapping
  public ResponseEntity<DeletionAcknowledgement> deleteOwn(
      HttpServletRequest request, HttpServletResponse response) {
    rejectOwnerSelection(request);
    deletionService.deleteOwn();
    if (!configuredCookieName.isBlank() && !configuredCookieName.matches("[A-Za-z0-9_-]{1,64}")) {
      throw new IllegalStateException("Configured session cookie name is invalid");
    }
    String cookieName =
        configuredCookieName.isBlank() ? "__Host-echo-session" : configuredCookieName;
    String pendingCookieName =
        configuredCookieName.isBlank() ? "__Host-echo-pending" : configuredCookieName + "_PENDING";
    String sameSite = configuredCookieName.isBlank() ? "Lax" : "None";
    String partitioned = configuredCookieName.isBlank() ? "" : "; Partitioned";
    String clear = "=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=" + sameSite + partitioned;
    response.addHeader(HttpHeaders.SET_COOKIE, cookieName + clear);
    response.addHeader(HttpHeaders.SET_COOKIE, pendingCookieName + clear);
    if (request.getHeader("Origin") == null && "true".equals(request.getHeader("X-Echo-Native"))) {
      response.setHeader("X-Echo-Native-Session", "");
    }
    return ResponseEntity.accepted()
        .cacheControl(CacheControl.noStore())
        .body(new DeletionAcknowledgement(UUID.randomUUID(), "ACCEPTED"));
  }

  @GetMapping
  public ResponseEntity<ProfileService.Profile> readOwn(HttpServletRequest request) {
    rejectOwnerSelection(request);
    return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.readOwn());
  }

  @PatchMapping
  public ResponseEntity<ProfileService.Profile> updateOwn(
      HttpServletRequest servletRequest, @Valid @RequestBody ProfileUpdateRequest request) {
    rejectOwnerSelection(servletRequest);
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(
            service.updateOwn(
                new ProfileService.ProfileUpdate(request.displayNickname(), request.locale())));
  }

  private static void rejectOwnerSelection(HttpServletRequest request) {
    if (request.getParameterMap().containsKey("accountId")) {
      throw new AccessDeniedException("Profile owner selection is not allowed");
    }
  }

  public record ProfileUpdateRequest(
      @Size(min = 1, max = 40) String displayNickname, @Size(min = 2, max = 20) String locale) {
    @JsonAnySetter
    public void rejectOtherFields(String field, Object value) {
      throw new IllegalArgumentException("Certified profile fields cannot be changed");
    }
  }

  public record DeletionAcknowledgement(UUID operationId, String status) {}
}
