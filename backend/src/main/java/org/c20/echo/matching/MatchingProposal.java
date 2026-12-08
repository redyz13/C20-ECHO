package org.c20.echo.matching;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "matching_proposals", schema = "echo")
public class MatchingProposal {
  @Id private UUID id;

  @Column(name = "request_id", nullable = false)
  private UUID requestId;

  @Column(name = "helper_id", nullable = false)
  private UUID helperId;

  @Column(nullable = false, length = 16)
  private String status;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @Column(name = "expires_at", nullable = false)
  private Instant expiresAt;

  @Column(name = "decided_at")
  private Instant decidedAt;

  @Column(name = "event_key", nullable = false, unique = true)
  private UUID eventKey;

  protected MatchingProposal() {}

  public MatchingProposal(
      UUID id,
      UUID requestId,
      UUID helperId,
      Instant createdAt,
      Instant expiresAt,
      UUID eventKey) {
    if (id == null
        || requestId == null
        || helperId == null
        || createdAt == null
        || expiresAt == null
        || !expiresAt.isAfter(createdAt)
        || eventKey == null) {
      throw new IllegalArgumentException("Matching proposal data is invalid");
    }
    this.id = id;
    this.requestId = requestId;
    this.helperId = helperId;
    this.status = "PENDING";
    this.createdAt = createdAt;
    this.expiresAt = expiresAt;
    this.eventKey = eventKey;
  }

  public boolean accept(Instant at) {
    if ("ACCEPTED".equals(status)) {
      return false;
    }
    requirePending(at);
    status = "ACCEPTED";
    decidedAt = at;
    return true;
  }

  public boolean reject(Instant at) {
    if ("REJECTED".equals(status)) {
      return false;
    }
    requirePending(at);
    status = "REJECTED";
    decidedAt = at;
    return true;
  }

  public boolean withdraw(Instant at) {
    if ("WITHDRAWN".equals(status) || "REJECTED".equals(status)) {
      return false;
    }
    if (!"PENDING".equals(status) && !"ACCEPTED".equals(status)) {
      throw new IllegalStateException("Proposal cannot be withdrawn");
    }
    status = "WITHDRAWN";
    decidedAt = at;
    return true;
  }

  public boolean expire(Instant at) {
    if (!"PENDING".equals(status) || expiresAt.isAfter(at)) {
      return false;
    }
    status = "WITHDRAWN";
    decidedAt = at;
    return true;
  }

  public UUID getId() {
    return id;
  }

  public UUID getRequestId() {
    return requestId;
  }

  public UUID getHelperId() {
    return helperId;
  }

  public String getStatus() {
    return status;
  }

  public Instant getCreatedAt() {
    return createdAt;
  }

  public Instant getExpiresAt() {
    return expiresAt;
  }

  public UUID getEventKey() {
    return eventKey;
  }

  private void requirePending(Instant at) {
    if (!"PENDING".equals(status) || at == null || !expiresAt.isAfter(at)) {
      throw new IllegalStateException("Proposal is no longer available");
    }
  }
}
