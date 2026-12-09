package org.c20.echo.audit;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import org.c20.echo.config.SecurityConfiguration;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AuditService {
  private final AuditRepository repository;
  private final Clock clock;

  public AuditService(AuditRepository repository, Clock clock) {
    this.repository = repository;
    this.clock = clock;
  }

  @Transactional
  public void record(Operation operation, ResourceType resourceType, UUID resourceId) {
    if (operation == null || resourceType == null || resourceId == null) {
      throw new IllegalArgumentException("Audit metadata is required");
    }
    requireOperationAuthority(operation);
    if (!matchesResourceType(operation, resourceType)) {
      throw new IllegalArgumentException("Audit resource type does not match the operation");
    }
    String actorReference = actorReference(SecurityConfiguration.requireActor());
    repository.save(
        new AuditEntity(
            UUID.randomUUID(),
            actorReference,
            operation.name(),
            resourceType.name(),
            resourceId,
            clock.instant()));
  }

  @Transactional(readOnly = true)
  public List<AuditRecord> reviewLatest() {
    SecurityConfiguration.requireAnyAuthority("ROLE_AUDITOR");
    return repository.findAllByOrderByRecordedAtDesc(PageRequest.of(0, 100)).stream()
        .map(
            event ->
                new AuditRecord(
                    event.getId(),
                    event.getActorReference(),
                    Operation.valueOf(event.getOperation()),
                    ResourceType.valueOf(event.getResourceType()),
                    event.getResourceId(),
                    event.getRecordedAt()))
        .toList();
  }

  private static String actorReference(String actor) {
    try {
      byte[] digest =
          MessageDigest.getInstance("SHA-256").digest(actor.getBytes(StandardCharsets.UTF_8));
      return HexFormat.of().formatHex(digest);
    } catch (NoSuchAlgorithmException exception) {
      throw new IllegalStateException("Audit actor pseudonymization is unavailable");
    }
  }

  private static void requireOperationAuthority(Operation operation) {
    switch (operation) {
      case CONTACT_DISCLOSURE -> SecurityConfiguration.requireAnyAuthority("ROLE_SUPERVISOR");
      case QUALIFICATION_READ, QUALIFICATION_UPDATE, FALLBACK_REPORT_REVIEW ->
          SecurityConfiguration.requireAnyAuthority("ROLE_SUPERVISOR");
      case ESCALATION_COMPLETED ->
          throw new org.springframework.security.access.AccessDeniedException(
              "Only the escalation scheduler records procedure completion");
      case HANDOVER -> SecurityConfiguration.requireAnyAuthority("ROLE_HELPER", "ROLE_SUPERVISOR");
    }
  }

  private static boolean matchesResourceType(Operation operation, ResourceType resourceType) {
    return switch (operation) {
      case CONTACT_DISCLOSURE -> resourceType == ResourceType.HELPER;
      case QUALIFICATION_READ, QUALIFICATION_UPDATE ->
          resourceType == ResourceType.QUALIFICATION || resourceType == ResourceType.HELPER;
      case HANDOVER, ESCALATION_COMPLETED -> resourceType == ResourceType.ESCALATION;
      case FALLBACK_REPORT_REVIEW -> resourceType == ResourceType.FALLBACK_REPORT;
    };
  }

  public enum Operation {
    CONTACT_DISCLOSURE,
    QUALIFICATION_READ,
    QUALIFICATION_UPDATE,
    HANDOVER,
    ESCALATION_COMPLETED,
    FALLBACK_REPORT_REVIEW
  }

  public enum ResourceType {
    HELPER,
    QUALIFICATION,
    ESCALATION,
    FALLBACK_REPORT
  }

  public record AuditRecord(
      UUID id,
      String actorReference,
      Operation operation,
      ResourceType resourceType,
      UUID resourceId,
      java.time.Instant recordedAt) {}
}
