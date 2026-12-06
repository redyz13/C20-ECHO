package org.c20.echo.audit;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(schema = "echo", name = "audit_events")
public class AuditEntity {
  @Id
  private UUID id;

  @Column(name = "actor_reference", nullable = false, length = 64)
  private String actorReference;

  @Column(nullable = false, length = 40)
  private String operation;

  @Column(name = "resource_type", nullable = false, length = 40)
  private String resourceType;

  @Column(name = "resource_id", nullable = false)
  private UUID resourceId;

  @Column(name = "recorded_at", nullable = false)
  private Instant recordedAt;

  protected AuditEntity() {}

  public AuditEntity(
      UUID id,
      String actorReference,
      String operation,
      String resourceType,
      UUID resourceId,
      Instant recordedAt) {
    this.id = id;
    this.actorReference = actorReference;
    this.operation = operation;
    this.resourceType = resourceType;
    this.resourceId = resourceId;
    this.recordedAt = recordedAt;
  }

  public UUID getId() {
    return id;
  }

  public String getActorReference() {
    return actorReference;
  }

  public String getOperation() {
    return operation;
  }

  public String getResourceType() {
    return resourceType;
  }

  public UUID getResourceId() {
    return resourceId;
  }

  public Instant getRecordedAt() {
    return recordedAt;
  }
}
