package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.PatternLayout;
import ch.qos.logback.classic.spi.ILoggingEvent;
import ch.qos.logback.core.read.ListAppender;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;
import org.c20.echo.audit.AuditEntity;
import org.c20.echo.audit.AuditRepository;
import org.c20.echo.audit.AuditService;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.slf4j.LoggerFactory;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;

class AuditAuthorizationTest {
  private final AuditRepository repository = mock(AuditRepository.class);
  private final Clock clock = Clock.fixed(Instant.parse("2026-01-02T03:04:05Z"), ZoneOffset.UTC);
  private final AuditService service = new AuditService(repository, clock);

  @AfterEach
  void clearSecurityContext() {
    SecurityContextHolder.clearContext();
  }

  @Test
  @DisplayName("IV_1_91a6bdd8f77bdd5e RNF_L_2 - authorized audit access exposes minimum metadata")
  void authorizedActorCanRecordAndAuditorCanReviewMetadata() {
    String actor = "synthetic-helper-actor";
    UUID resourceId = UUID.randomUUID();
    SecurityContextHolder.getContext()
        .setAuthentication(authentication(actor, "ROLE_HELPER", "ROLE_AUDITOR"));
    when(repository.findAllByOrderByRecordedAtDesc(any()))
        .thenAnswer(
            invocation -> {
              AuditEntity entity = captureSavedEntity();
              return List.of(entity);
            });

    service.record(
        AuditService.Operation.HANDOVER, AuditService.ResourceType.ESCALATION, resourceId);
    List<AuditService.AuditRecord> records = service.reviewLatest();

    ArgumentCaptor<AuditEntity> captor = ArgumentCaptor.forClass(AuditEntity.class);
    verify(repository).save(captor.capture());
    AuditEntity saved = captor.getValue();
    assertEquals(1, records.size());
    assertEquals(AuditService.Operation.HANDOVER, records.get(0).operation());
    assertEquals(AuditService.ResourceType.ESCALATION, records.get(0).resourceType());
    assertEquals(resourceId, records.get(0).resourceId());
    assertEquals(clock.instant(), records.get(0).recordedAt());
    assertFalse(saved.getActorReference().contains(actor));
    assertTrue(Pattern.matches("[0-9a-f]{64}", saved.getActorReference()));
    assertEquals("HANDOVER", saved.getOperation());
    assertEquals("ESCALATION", saved.getResourceType());
    assertEquals(resourceId, saved.getResourceId());
    verify(repository).findAllByOrderByRecordedAtDesc(any());
  }

  @Test
  @DisplayName("IV_1_91a6bdd8f77bdd5e RNF_L_2 - unauthorized log access is denied")
  void unrelatedOrUnauthenticatedActorCannotReviewAuditLog() {
    SecurityContextHolder.getContext()
        .setAuthentication(authentication("synthetic-unrelated-actor", "ROLE_CALLER"));

    assertThrows(AccessDeniedException.class, service::reviewLatest);
    verifyNoInteractions(repository);

    SecurityContextHolder.clearContext();
    assertThrows(AccessDeniedException.class, service::reviewLatest);
    verifyNoInteractions(repository);
  }

  private AuditEntity captureSavedEntity() {
    ArgumentCaptor<AuditEntity> captor = ArgumentCaptor.forClass(AuditEntity.class);
    verify(repository).save(captor.capture());
    return captor.getValue();
  }

  private UsernamePasswordAuthenticationToken authentication(String actor, String... authorities) {
    return new UsernamePasswordAuthenticationToken(
        actor,
        "synthetic-credential",
        java.util.Arrays.stream(authorities).map(SimpleGrantedAuthority::new).toList());
  }

  @Test
  @DisplayName("IV_1_91a6bdd8f77bdd5e RNF_L_2 - sensitive data excluded from diagnostics")
  void sensitiveContextNeverEntersAuditRecordsOrDiagnostics() {
    Logger root = (Logger) LoggerFactory.getLogger(org.slf4j.Logger.ROOT_LOGGER_NAME);
    var sink = new ListAppender<ILoggingEvent>();
    sink.setContext(root.getLoggerContext());
    sink.start();
    var layout = new PatternLayout();
    layout.setContext(root.getLoggerContext());
    layout.setPattern("%level %logger %msg %mdc %ex%n");
    layout.start();
    root.addAppender(sink);
    try {
      var sensitive =
          List.of(
              "synthetic-private-identity",
              "synthetic-credential",
              "synthetic-token",
              "synthetic-message",
              "synthetic-audio");
      var auth = authentication(sensitive.getFirst(), "ROLE_HELPER", "ROLE_AUDITOR");
      auth.setDetails(sensitive.subList(2, sensitive.size()));
      SecurityContextHolder.getContext().setAuthentication(auth);
      UUID resource = UUID.randomUUID();
      service.record(
          AuditService.Operation.HANDOVER, AuditService.ResourceType.ESCALATION, resource);
      AuditEntity saved = captureSavedEntity();
      when(repository.findAllByOrderByRecordedAtDesc(any())).thenReturn(List.of(saved));
      var record = service.reviewLatest().getFirst();
      assertEquals(resource, record.resourceId());
      var unrelated = authentication(sensitive.getFirst(), "ROLE_CALLER");
      unrelated.setDetails(auth.getDetails());
      SecurityContextHolder.getContext().setAuthentication(unrelated);
      var denied = assertThrows(AccessDeniedException.class, service::reviewLatest);
      root.warn("synthetic audit diagnostic capture control");
      String diagnostics =
          sink.list.stream().map(layout::doLayout).collect(java.util.stream.Collectors.joining());
      assertTrue(diagnostics.contains("synthetic audit diagnostic capture control"));
      String observed = diagnostics + record + saved.getActorReference() + denied;
      for (String value : sensitive) {
        assertFalse(observed.contains(value));
      }
    } finally {
      root.detachAppender(sink);
      sink.stop();
      layout.stop();
    }
  }
}
