package org.c20.echo.communication;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "listening_sessions", schema = "echo")
public class ListeningSessionContext {
  @Id private UUID id;

  @Column(name = "request_id", nullable = false, unique = true)
  private UUID requestId;

  @Column(name = "caller_reference", nullable = false, length = 64)
  private String callerReference;

  @Column(name = "helper_id", nullable = false)
  private UUID helperId;

  @Column(name = "caller_nickname", nullable = false, length = 40)
  private String callerNickname;

  @Column(name = "helper_nickname", nullable = false, length = 40)
  private String helperNickname;

  @Column(name = "caller_is_minor", nullable = false)
  private boolean callerIsMinor;

  @Column(name = "desired_channel", nullable = false, length = 8)
  private String desiredChannel;

  @Column(nullable = false, length = 16)
  private String status;

  @Column(name = "escalation_active", nullable = false)
  private boolean escalationActive;

  @Column(name = "started_at", nullable = false)
  private Instant startedAt;

  @Column(name = "ended_at")
  private Instant endedAt;

  protected ListeningSessionContext() {}

  public ListeningSessionContext(
      UUID id,
      UUID requestId,
      String callerReference,
      UUID helperId,
      String callerNickname,
      String helperNickname,
      boolean callerIsMinor,
      String desiredChannel,
      Instant startedAt) {
    this.id = id;
    this.requestId = requestId;
    this.callerReference = callerReference;
    this.helperId = helperId;
    this.callerNickname = callerNickname;
    this.helperNickname = helperNickname;
    this.callerIsMinor = callerIsMinor;
    this.desiredChannel = desiredChannel;
    this.status = "ACTIVE";
    this.startedAt = startedAt;
  }

  public void terminate(Instant at) {
    if (!"ACTIVE".equals(status)) {
      throw new IllegalStateException("Session is no longer active");
    }
    if (escalationActive) {
      throw new IllegalStateException("Session cannot close during active escalation");
    }
    status = "TERMINATED";
    endedAt = at;
  }

  public void interrupt(Instant at) {
    if (!"ACTIVE".equals(status)) {
      throw new IllegalStateException("Session is no longer active");
    }
    status = "INTERRUPTED";
    endedAt = at;
  }

  public void activateEscalation() {
    if (!"ACTIVE".equals(status) || escalationActive) {
      throw new IllegalStateException("Session cannot enter escalation");
    }
    escalationActive = true;
  }

  public void resolveEscalation() {
    if (!"ACTIVE".equals(status) || !escalationActive) {
      throw new IllegalStateException("Session has no active escalation");
    }
    escalationActive = false;
  }

  public UUID getId() {
    return id;
  }

  public UUID getRequestId() {
    return requestId;
  }

  public String getCallerReference() {
    return callerReference;
  }

  public UUID getHelperId() {
    return helperId;
  }

  public String getCallerNickname() {
    return callerNickname;
  }

  public String getHelperNickname() {
    return helperNickname;
  }

  public boolean isCallerMinor() {
    return callerIsMinor;
  }

  public String getDesiredChannel() {
    return desiredChannel;
  }

  public String getStatus() {
    return status;
  }

  public boolean isEscalationActive() {
    return escalationActive;
  }

  public Instant getStartedAt() {
    return startedAt;
  }
}
