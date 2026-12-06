package org.c20.echo.notifications;

import java.util.List;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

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
}
