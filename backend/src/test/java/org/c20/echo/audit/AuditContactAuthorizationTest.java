package org.c20.echo.audit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

import java.time.Clock;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

class AuditContactAuthorizationTest {
  private final AuditRepository repository = mock(AuditRepository.class);
  private final AuditService service = new AuditService(repository, Clock.systemUTC());

  @AfterEach
  void clearContext() {
    SecurityContextHolder.clearContext();
  }

  @Test
  void contactDisclosureRejectsUnauthorizedRoles() {
    UUID helperId = UUID.randomUUID();

    for (String role : List.of("ROLE_CALLER", "ROLE_HELPER", "ROLE_AUDITOR")) {
      authenticate(role);
      assertThrows(
          AccessDeniedException.class,
          () ->
              service.record(
                  AuditService.Operation.CONTACT_DISCLOSURE,
                  AuditService.ResourceType.HELPER,
                  helperId));
      verifyNoInteractions(repository);
    }
  }

  @Test
  void contactDisclosureRejectsUnauthenticatedActors() {
    SecurityContextHolder.clearContext();
    assertThrows(
        AccessDeniedException.class,
        () ->
            service.record(
                AuditService.Operation.CONTACT_DISCLOSURE,
                AuditService.ResourceType.HELPER,
                UUID.randomUUID()));
    verifyNoInteractions(repository);
  }

  @Test
  void supervisorCanRecordContactDisclosure() {
    authenticate("ROLE_SUPERVISOR");
    UUID helperId = UUID.randomUUID();

    service.record(
        AuditService.Operation.CONTACT_DISCLOSURE, AuditService.ResourceType.HELPER, helperId);

    var captor = ArgumentCaptor.forClass(AuditEntity.class);
    verify(repository).save(captor.capture());
    assertEquals("CONTACT_DISCLOSURE", captor.getValue().getOperation());
    assertEquals("HELPER", captor.getValue().getResourceType());
    assertEquals(helperId, captor.getValue().getResourceId());
  }

  private void authenticate(String role) {
    SecurityContextHolder.getContext()
        .setAuthentication(
            new UsernamePasswordAuthenticationToken(
                "synthetic-actor",
                "synthetic-credential",
                List.of(new SimpleGrantedAuthority(role))));
  }
}
