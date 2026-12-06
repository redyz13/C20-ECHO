package org.c20.echo.notifications;

import java.util.List;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestController
@RequestMapping("/api/v1/notifications")
public class NotificationController {
  private final NotificationService service;

  public NotificationController(NotificationService service) {
    this.service = service;
  }

  @GetMapping
  public List<NotificationResponse> list() {
    return service.listForCurrentRecipient();
  }

  @DeleteMapping("/{notificationId}")
  public ResponseEntity<Void> withdraw(@PathVariable UUID notificationId) {
    service.withdrawForCurrentRecipient(notificationId);
    return ResponseEntity.noContent().build();
  }

  @RestControllerAdvice
  public static class ApiExceptionHandler {
    @ExceptionHandler(AccessDeniedException.class)
    public ResponseEntity<SecurityConfiguration.ErrorResponse> forbidden() {
      return ResponseEntity.status(HttpStatus.FORBIDDEN).body(error("ACCESS_DENIED"));
    }

    @ExceptionHandler(IllegalArgumentException.class)
    public ResponseEntity<SecurityConfiguration.ErrorResponse> invalidRequest() {
      return ResponseEntity.badRequest().body(error("INVALID_REQUEST"));
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<SecurityConfiguration.ErrorResponse> internalError() {
      return ResponseEntity.internalServerError().body(error("INTERNAL_ERROR"));
    }

    private static SecurityConfiguration.ErrorResponse error(String code) {
      return new SecurityConfiguration.ErrorResponse(code, UUID.randomUUID().toString());
    }
  }
}
