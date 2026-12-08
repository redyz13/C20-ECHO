package org.c20.echo.helpers;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "helper_qualifications", schema = "echo")
public class Qualification {
  @Id private UUID id;

  @Column(name = "helper_id", nullable = false)
  private UUID helperId;

  @Column(name = "qualification_code", nullable = false, length = 40)
  private String qualificationCode;

  @Column(nullable = false)
  private boolean active;

  @Column(name = "partner_verified", nullable = false)
  private boolean partnerVerified;

  @Column(name = "accepts_minor_callers", nullable = false)
  private boolean acceptsMinorCallers;

  @Column(name = "updated_at", nullable = false)
  private Instant updatedAt;

  protected Qualification() {}

  public Qualification(
      UUID id,
      UUID helperId,
      String qualificationCode,
      boolean active,
      boolean partnerVerified,
      boolean acceptsMinorCallers,
      Instant updatedAt) {
    this.id = id;
    this.helperId = helperId;
    this.qualificationCode = qualificationCode;
    this.active = active;
    this.partnerVerified = partnerVerified;
    this.acceptsMinorCallers = acceptsMinorCallers;
    this.updatedAt = updatedAt;
  }

  public UUID getId() {
    return id;
  }

  public UUID getHelperId() {
    return helperId;
  }

  public String getQualificationCode() {
    return qualificationCode;
  }

  public boolean isActive() {
    return active;
  }

  public boolean isPartnerVerified() {
    return partnerVerified;
  }

  public boolean acceptsMinorCallers() {
    return acceptsMinorCallers;
  }

  public Instant getUpdatedAt() {
    return updatedAt;
  }
}
