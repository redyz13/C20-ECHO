package org.c20.echo.requests;

import jakarta.persistence.CollectionTable;
import jakarta.persistence.Column;
import jakarta.persistence.ElementCollection;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.OrderBy;
import jakarta.persistence.PostLoad;
import jakarta.persistence.Table;
import jakarta.persistence.Transient;
import java.time.Instant;
import java.util.Set;
import java.util.TreeSet;
import java.util.UUID;

@Entity
@Table(name = "listening_requests", schema = "echo")
public class ListeningRequest {
  @Id private UUID id;

  @Column(name = "caller_reference", nullable = false, length = 64)
  private String callerReference;

  @Column(name = "caller_account_id")
  private UUID callerAccountId;

  @Column(name = "caller_session_id")
  private UUID callerSessionId;

  @Column(name = "caller_mode", nullable = false, length = 16)
  private String callerMode;

  @Column(name = "caller_is_minor", nullable = false)
  private boolean callerIsMinor;

  @ElementCollection(fetch = FetchType.EAGER)
  @CollectionTable(
      name = "listening_request_categories",
      schema = "echo",
      joinColumns = @JoinColumn(name = "request_id"))
  @Column(name = "category_id", nullable = false, length = 40)
  @OrderBy("category_id ASC")
  private Set<String> categoryIds = new TreeSet<>();

  @Column(length = 500)
  private String description;

  @Column(name = "desired_channel", nullable = false, length = 8)
  private String desiredChannel;

  @Column(nullable = false, length = 24)
  private String status;

  @Column(name = "assigned_helper_id")
  private UUID assignedHelperId;

  @Column(name = "session_id")
  private UUID sessionId;

  @Column(name = "created_at", nullable = false)
  private Instant createdAt;

  @Column(name = "updated_at", nullable = false)
  private Instant updatedAt;

  @Column(name = "overall_deadline", nullable = false)
  private Instant overallDeadline;

  @Column(name = "proposal_deadline")
  private Instant proposalDeadline;

  @Column(name = "caller_last_seen_at", nullable = false)
  private Instant callerLastSeenAt;

  @Column(name = "decision_at")
  private Instant decisionAt;

  @Transient private ListeningRequestState currentState;

  protected ListeningRequest() {}

  public ListeningRequest(
      UUID id,
      String callerReference,
      UUID callerAccountId,
      UUID callerSessionId,
      String callerMode,
      boolean callerIsMinor,
      Set<String> categoryIds,
      String description,
      String desiredChannel,
      Instant createdAt,
      Instant overallDeadline) {
    if (id == null
        || callerReference == null
        || callerReference.isBlank()
        || callerMode == null
        || categoryIds == null
        || categoryIds.isEmpty()
        || desiredChannel == null
        || createdAt == null
        || overallDeadline == null
        || !overallDeadline.isAfter(createdAt)) {
      throw new IllegalArgumentException("Listening request data is invalid");
    }
    this.id = id;
    this.callerReference = callerReference;
    this.callerAccountId = callerAccountId;
    this.callerSessionId = callerSessionId;
    this.callerMode = callerMode;
    this.callerIsMinor = callerIsMinor;
    this.categoryIds = new TreeSet<>(categoryIds);
    this.description = description;
    this.desiredChannel = desiredChannel;
    this.status = "CREATED";
    this.createdAt = createdAt;
    this.updatedAt = createdAt;
    this.overallDeadline = overallDeadline;
    this.callerLastSeenAt = createdAt;
    this.currentState = new CreatedRequestState();
  }

  @PostLoad
  private void restoreState() {
    currentState = ListeningRequestState.from(status);
  }

  public void submit(Instant at) {
    transition(currentState().submit(), at);
  }

  public void cancel(Instant at) {
    transition(currentState().cancel(), at);
    assignedHelperId = null;
    sessionId = null;
    proposalDeadline = null;
  }

  public void cancelInDecisionTick(Instant at) {
    if (!"IN_PROGRESS".equals(status) || decisionAt == null || !decisionAt.equals(at)) {
      throw new IllegalStateException("Request can no longer be cancelled");
    }
    currentState = new CancelledRequestState();
    status = currentState.status();
    assignedHelperId = null;
    sessionId = null;
    proposalDeadline = null;
    updatedAt = at;
  }

  public void unassign(Instant at) {
    transition(currentState().unassign(), at);
    proposalDeadline = null;
  }

  public void assign(UUID helperId, UUID listeningSessionId, Instant at) {
    if (helperId == null || listeningSessionId == null) {
      throw new IllegalArgumentException("Assignment data is invalid");
    }
    transition(currentState().accept(), at);
    assignedHelperId = helperId;
    sessionId = listeningSessionId;
    decisionAt = at;
    proposalDeadline = null;
  }

  public void awaitFeedback(Instant at) {
    transition(currentState().sessionEnded(callerMode.equals("SAP_GUEST")), at);
  }

  public void completeFeedback(Instant at) {
    transition(currentState().feedbackSubmitted(), at);
  }

  public void recordCallerPresence(Instant at) {
    if (!"WAITING".equals(status)) {
      throw new IllegalStateException("Caller presence applies only while matching");
    }
    callerLastSeenAt = at;
  }

  public void setProposalDeadline(Instant deadline, Instant at) {
    if (!"WAITING".equals(status)
        || deadline == null
        || !deadline.isAfter(at)
        || deadline.isAfter(overallDeadline)) {
      throw new IllegalArgumentException("Proposal deadline is invalid");
    }
    proposalDeadline = deadline;
    updatedAt = at;
  }

  public UUID getId() {
    return id;
  }

  public String getCallerReference() {
    return callerReference;
  }

  public UUID getCallerAccountId() {
    return callerAccountId;
  }

  public UUID getCallerSessionId() {
    return callerSessionId;
  }

  public String getCallerMode() {
    return callerMode;
  }

  public boolean isCallerMinor() {
    return callerIsMinor;
  }

  public Set<String> getCategoryIds() {
    return Set.copyOf(categoryIds);
  }

  public String getDescription() {
    return description;
  }

  public String getDesiredChannel() {
    return desiredChannel;
  }

  public String getStatus() {
    return status;
  }

  public UUID getAssignedHelperId() {
    return assignedHelperId;
  }

  public UUID getSessionId() {
    return sessionId;
  }

  public Instant getCreatedAt() {
    return createdAt;
  }

  public Instant getUpdatedAt() {
    return updatedAt;
  }

  public Instant getOverallDeadline() {
    return overallDeadline;
  }

  public Instant getProposalDeadline() {
    return proposalDeadline;
  }

  public Instant getCallerLastSeenAt() {
    return callerLastSeenAt;
  }

  public Instant getDecisionAt() {
    return decisionAt;
  }

  private ListeningRequestState currentState() {
    if (currentState == null) {
      currentState = ListeningRequestState.from(status);
    }
    return currentState;
  }

  private void transition(ListeningRequestState next, Instant at) {
    if (at == null) {
      throw new IllegalArgumentException("Transition time is required");
    }
    currentState = next;
    status = next.status();
    updatedAt = at;
  }
}
