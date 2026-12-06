package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import java.util.UUID;
import org.c20.echo.EchoApplication;
import org.c20.echo.notifications.NotificationResponse;
import org.c20.echo.notifications.NotificationService;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

class NotificationRecipientScopeTest {
  @Test
  void recipientIsolationDuplicateDeliveryAndLateWithdrawalUseRealPersistence() {
    try (PostgreSQLContainer database =
        new PostgreSQLContainer(
            DockerImageName.parse(
                "postgres@sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5"))) {
      database.start();
      try (var context =
          SpringApplication.run(
              EchoApplication.class,
              "--server.port=0",
              "--spring.datasource.url=" + database.getJdbcUrl(),
              "--spring.datasource.username=" + database.getUsername(),
              "--spring.datasource.password=" + database.getPassword(),
              "--echo.client.allowed-origins=https://echo.example.test")) {
        var service = context.getBean(NotificationService.class);
        UUID event = UUID.randomUUID();
        var type = NotificationResponse.Type.MATCHING_PROPOSAL;
        service.deliver("synthetic-a", event, type, "synthetic-resource");
        service.deliver("synthetic-a", event, type, "synthetic-resource");
        service.deliver("synthetic-b", event, type, "synthetic-resource");
        authenticate("synthetic-a");
        var first = service.listForCurrentRecipient();
        assertEquals(1, first.size());
        assertEquals(type, first.getFirst().type());
        UUID id = first.getFirst().notificationId();
        authenticate("synthetic-b");
        var second = service.listForCurrentRecipient();
        assertEquals(1, second.size());
        assertNotEquals(id, second.getFirst().notificationId());
        service.withdrawForCurrentRecipient(id);
        assertEquals(second, service.listForCurrentRecipient());
        authenticate("synthetic-a");
        assertEquals(first, service.listForCurrentRecipient());
        service.withdrawForCurrentRecipient(id);
        service.withdrawForCurrentRecipient(id);
        service.deliver("synthetic-a", event, type, "synthetic-resource");
        assertTrue(service.listForCurrentRecipient().isEmpty());
        authenticate("synthetic-b");
        assertEquals(second, service.listForCurrentRecipient());
        SecurityContextHolder.clearContext();
        assertThrows(AccessDeniedException.class, service::listForCurrentRecipient);
        assertThrows(AccessDeniedException.class, () -> service.withdrawForCurrentRecipient(id));
      } finally {
        SecurityContextHolder.clearContext();
      }
    }
  }

  private void authenticate(String actor) {
    SecurityContextHolder.getContext()
        .setAuthentication(
            new UsernamePasswordAuthenticationToken(
                actor, "synthetic-credential", List.of(new SimpleGrantedAuthority("ROLE_CALLER"))));
  }
}
