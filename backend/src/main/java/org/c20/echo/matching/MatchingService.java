package org.c20.echo.matching;

import com.fasterxml.jackson.annotation.JsonInclude;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.OptionalDouble;
import java.util.UUID;
import java.util.concurrent.CompletionException;
import java.util.stream.Collectors;
import org.c20.echo.communication.ListeningSessionContext;
import org.c20.echo.communication.ListeningSessionRepository;
import org.c20.echo.communication.SessionInitiationService;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.feedback.FeedbackAffinityProvider;
import org.c20.echo.notifications.NotificationResponse;
import org.c20.echo.notifications.NotificationService;
import org.c20.echo.requests.ListeningRequest;
import org.c20.echo.requests.ListeningRequestRepository;
import org.c20.echo.requests.RequestTransitionService;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class MatchingService {
  private final ListeningRequestRepository requests;
  private final MatchingProposalRepository proposals;
  private final EligibleParticipantProvider participants;
  private final ObjectProvider<FeedbackAffinityProvider> affinityProviders;
  private final RequestTransitionService transitions;
  private final SessionInitiationService sessionInitiation;
  private final ListeningSessionRepository sessions;
  private final NotificationService notifications;
  private final Clock clock;
  private final Duration proposalWindow;
  private final int groupSize;

  @Value("${echo.matching.reconnect-grace:PT60S}")
  private Duration reconnectGrace = Duration.ofSeconds(60);

  public MatchingService(
      ListeningRequestRepository requests,
      MatchingProposalRepository proposals,
      EligibleParticipantProvider participants,
      ObjectProvider<FeedbackAffinityProvider> affinityProviders,
      RequestTransitionService transitions,
      SessionInitiationService sessionInitiation,
      ListeningSessionRepository sessions,
      NotificationService notifications,
      Clock clock,
      @Value("${echo.matching.proposal-window:PT30S}") Duration proposalWindow,
      @Value("${echo.matching.group-size:3}") int groupSize) {
    if (proposalWindow == null || proposalWindow.isNegative() || proposalWindow.isZero()) {
      throw new IllegalArgumentException("Proposal window must be positive");
    }
    if (groupSize < 1 || groupSize > 3) {
      throw new IllegalArgumentException("Matching group size must be between one and three");
    }
    this.requests = requests;
    this.proposals = proposals;
    this.participants = participants;
    this.affinityProviders = affinityProviders;
    this.transitions = transitions;
    this.sessionInitiation = sessionInitiation;
    this.sessions = sessions;
    this.notifications = notifications;
    this.clock = clock;
    this.proposalWindow = proposalWindow;
    this.groupSize = groupSize;
  }

  @Transactional
  public void startMatching(UUID requestId) {
    ListeningRequest request =
        requests
            .findForUpdate(requestId)
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    if (!"WAITING".equals(request.getStatus())
        || !proposals.findAllByRequestIdAndStatus(requestId, "PENDING").isEmpty()) {
      return;
    }
    matchNext(request, clock.instant());
  }

  @Transactional
  public ProposalDecision accept(UUID proposalId) {
    UUID helperId = currentHelperId();
    MatchingProposal initial =
        proposals
            .findById(proposalId)
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    ListeningRequest request =
        requests
            .findForUpdate(initial.getRequestId())
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    MatchingProposal proposal =
        proposals
            .findForUpdate(proposalId)
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    if (!proposal.getHelperId().equals(helperId)) {
      throw new RequestTransitionService.RequestNotFoundException();
    }
    if ("ACCEPTED".equals(proposal.getStatus())
        && helperId.equals(request.getAssignedHelperId())
        && request.getSessionId() != null) {
      return new ProposalDecision(proposal.getId(), "ACCEPTED", request.getSessionId());
    }
    Instant now = decisionTime();
    if (!"WAITING".equals(request.getStatus())
        || !"PENDING".equals(proposal.getStatus())
        || !proposal.getExpiresAt().isAfter(now)
        || !request.getOverallDeadline().isAfter(now)) {
      throw new MatchingException(HttpStatus.CONFLICT, "PROPOSAL_EXPIRED");
    }
    if (eligibleParticipants(request, now).stream()
        .noneMatch(candidate -> helperId.toString().equals(candidate.participantId()))) {
      throw new MatchingException(HttpStatus.CONFLICT, "HELPER_NO_LONGER_ELIGIBLE");
    }
    ListeningSessionContext session = sessionInitiation.initiate(request, helperId);
    transitions.helperAccepted(request.getId(), helperId, session.getId(), now);
    proposal.accept(now);
    proposals.save(proposal);
    withdrawPending(request, now, proposal);
    notifications.withdrawEvent(helperId.toString(), proposal.getEventKey());
    notifications.deliver(
        request.getCallerReference(),
        eventKey(request.getId(), "assigned"),
        NotificationResponse.Type.REQUEST_OUTCOME,
        request.getId().toString());
    return new ProposalDecision(proposal.getId(), "ACCEPTED", session.getId());
  }

  @Transactional
  public void reject(UUID proposalId) {
    UUID helperId = currentHelperId();
    MatchingProposal initial =
        proposals
            .findById(proposalId)
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    ListeningRequest request =
        requests
            .findForUpdate(initial.getRequestId())
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    MatchingProposal proposal =
        proposals
            .findForUpdate(proposalId)
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    if (!proposal.getHelperId().equals(helperId)) {
      throw new RequestTransitionService.RequestNotFoundException();
    }
    if ("REJECTED".equals(proposal.getStatus())) {
      return;
    }
    Instant now = clock.instant();
    if (!"WAITING".equals(request.getStatus())) {
      throw new MatchingException(HttpStatus.CONFLICT, "STATE_CONFLICT");
    }
    try {
      proposal.reject(now);
    } catch (IllegalStateException exception) {
      throw new MatchingException(HttpStatus.CONFLICT, "PROPOSAL_EXPIRED");
    }
    proposals.save(proposal);
    notifications.withdrawEvent(helperId.toString(), proposal.getEventKey());
    continueWhenGroupResolved(request, now);
  }

  @Transactional
  public void cancelForCaller(UUID requestId, String callerReference) {
    ListeningRequest request =
        requests
            .findForUpdate(requestId)
            .orElseThrow(RequestTransitionService.RequestNotFoundException::new);
    if (!request.getCallerReference().equals(callerReference)) {
      throw new RequestTransitionService.RequestNotFoundException();
    }
    if ("CANCELLED".equals(request.getStatus())) {
      return;
    }
    Instant now = decisionTime();
    boolean sameTickAssignment =
        "IN_PROGRESS".equals(request.getStatus())
            && request.getDecisionAt() != null
            && request.getDecisionAt().equals(now);
    if (!"WAITING".equals(request.getStatus()) && !sameTickAssignment) {
      throw new MatchingException(HttpStatus.CONFLICT, "STATE_CONFLICT");
    }
    UUID assignedHelper = request.getAssignedHelperId();
    UUID sessionId = request.getSessionId();
    transitions.cancel(requestId, now);
    withdrawPending(request, now, null);
    if (sameTickAssignment && sessionId != null) {
      if (assignedHelper != null) {
        proposals
            .findByRequestIdAndHelperId(requestId, assignedHelper)
            .filter(proposal -> proposal.withdraw(now))
            .ifPresent(
                proposal -> {
                  proposals.save(proposal);
                  notifications.withdrawEvent(assignedHelper.toString(), proposal.getEventKey());
                });
      }
      sessions.deleteById(sessionId);
      notifications.withdrawEvent(callerReference, eventKey(requestId, "assigned"));
      if (assignedHelper != null) {
        notifications.deliver(
            assignedHelper.toString(),
            eventKey(requestId, "cancelled-assignment"),
            NotificationResponse.Type.REQUEST_OUTCOME,
            requestId.toString());
      }
    }
  }

  @Transactional(readOnly = true)
  public List<ProposalView> listForCurrentHelper() {
    UUID helperId = currentHelperId();
    Instant now = clock.instant();
    List<ProposalView> views = new ArrayList<>();
    for (MatchingProposal proposal : proposals.findPendingForHelper(helperId, now)) {
      ListeningRequest request = requests.findById(proposal.getRequestId()).orElse(null);
      if (request != null && "WAITING".equals(request.getStatus())) {
        views.add(view(proposal, request, null));
      }
    }
    sessions
        .findFirstByHelperIdAndStatus(helperId, "ACTIVE")
        .ifPresent(
            session ->
                proposals
                    .findByRequestIdAndHelperId(session.getRequestId(), helperId)
                    .ifPresent(
                        proposal ->
                            requests
                                .findById(session.getRequestId())
                                .ifPresent(
                                    request ->
                                        views.add(view(proposal, request, session.getId())))));
    return List.copyOf(views);
  }

  private ProposalView view(MatchingProposal proposal, ListeningRequest request, UUID sessionId) {
    return new ProposalView(
        proposal.getId(),
        request.getId(),
        proposal.getStatus(),
        proposal.getCreatedAt(),
        request.getCategoryIds().stream().sorted().toList(),
        sessionId == null ? request.getDescription() : null,
        request.getDesiredChannel(),
        proposal.getExpiresAt(),
        sessionId);
  }

  @Transactional
  public void expireDueWork() {
    Instant now = clock.instant();
    for (MatchingProposal proposal : proposals.findExpired(now)) {
      ListeningRequest request = requests.findForUpdate(proposal.getRequestId()).orElse(null);
      if (request == null || !"WAITING".equals(request.getStatus())) {
        continue;
      }
      MatchingProposal locked = proposals.findForUpdate(proposal.getId()).orElse(null);
      if (locked == null || !locked.expire(now)) {
        continue;
      }
      proposals.save(locked);
      notifications.withdrawEvent(locked.getHelperId().toString(), locked.getEventKey());
      continueWhenGroupResolved(request, now);
    }
    for (UUID candidate : requests.findWaitingPastOverallDeadline(now)) {
      ListeningRequest request = requests.findForUpdate(candidate).orElse(null);
      if (request != null && "WAITING".equals(request.getStatus())) {
        makeUnassigned(request, now);
      }
    }
    Instant reconnectCutoff = now.minus(reconnectGrace);
    for (UUID candidate : requests.findWaitingWithStaleCaller(reconnectCutoff)) {
      ListeningRequest request = requests.findForUpdate(candidate).orElse(null);
      if (request != null
          && "WAITING".equals(request.getStatus())
          && !request.getCallerLastSeenAt().isAfter(reconnectCutoff)) {
        transitions.cancel(request.getId(), now);
        withdrawPending(request, now, null);
        notifications.deliver(
            request.getCallerReference(),
            eventKey(request.getId(), "caller-disconnected"),
            NotificationResponse.Type.REQUEST_OUTCOME,
            request.getId().toString());
      }
    }
  }

  private Instant decisionTime() {
    // PostgreSQL persists timestamps at microsecond precision.
    return clock.instant().truncatedTo(ChronoUnit.MICROS);
  }

  private void matchNext(ListeningRequest request, Instant now) {
    if (!"WAITING".equals(request.getStatus())) {
      return;
    }
    if (!request.getOverallDeadline().isAfter(now)) {
      makeUnassigned(request, now);
      return;
    }
    List<UUID> contacted =
        proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING").stream()
            .map(MatchingProposal::getHelperId)
            .collect(Collectors.toCollection(ArrayList::new));
    proposals.findAllByRequestIdAndStatus(request.getId(), "REJECTED").stream()
        .map(MatchingProposal::getHelperId)
        .forEach(contacted::add);
    proposals.findAllByRequestIdAndStatus(request.getId(), "WITHDRAWN").stream()
        .map(MatchingProposal::getHelperId)
        .forEach(contacted::add);
    List<EligibleParticipantProvider.EligibleParticipant> selected =
        eligibleParticipants(request, now).stream()
            .filter(
                participant -> !contacted.contains(UUID.fromString(participant.participantId())))
            .sorted(candidateOrder(request))
            .limit(groupSize)
            .toList();
    if (selected.isEmpty()) {
      makeUnassigned(request, now);
      return;
    }
    Instant deadline = min(now.plus(proposalWindow), request.getOverallDeadline());
    if (!deadline.isAfter(now)) {
      makeUnassigned(request, now);
      return;
    }
    request.setProposalDeadline(deadline, now);
    List<MatchingProposal> group = new ArrayList<>();
    for (var participant : selected) {
      UUID helperId = UUID.fromString(participant.participantId());
      UUID proposalId = UUID.randomUUID();
      MatchingProposal proposal =
          new MatchingProposal(
              proposalId,
              request.getId(),
              helperId,
              now,
              deadline,
              UUID.nameUUIDFromBytes(("proposal:" + proposalId).getBytes(StandardCharsets.UTF_8)));
      group.add(proposal);
    }
    proposals.saveAll(group);
    for (MatchingProposal proposal : group) {
      notifications.deliver(
          proposal.getHelperId().toString(),
          proposal.getEventKey(),
          NotificationResponse.Type.MATCHING_PROPOSAL,
          proposal.getId().toString());
    }
  }

  private List<EligibleParticipantProvider.EligibleParticipant> eligibleParticipants(
      ListeningRequest request, Instant now) {
    try {
      return participants
          .findEligible(
              new EligibleParticipantProvider.EligibilityCriteria(
                  request.getId().toString(),
                  request.getCategoryIds().stream().sorted().toList(),
                  request.isCallerMinor(),
                  now))
          .toCompletableFuture()
          .join();
    } catch (CompletionException exception) {
      throw new MatchingException(HttpStatus.SERVICE_UNAVAILABLE, "ELIGIBILITY_UNAVAILABLE");
    }
  }

  private Comparator<EligibleParticipantProvider.EligibleParticipant> candidateOrder(
      ListeningRequest request) {
    FeedbackAffinityProvider affinity =
        "ORDINARY".equals(request.getCallerMode()) ? affinityProviders.getIfAvailable() : null;
    return (first, second) -> {
      double firstAffinity = score(affinity, request, first);
      double secondAffinity = score(affinity, request, second);
      int rank = Double.compare(secondAffinity, firstAffinity);
      return rank != 0 ? rank : first.participantId().compareTo(second.participantId());
    };
  }

  private static double score(
      FeedbackAffinityProvider affinity,
      ListeningRequest request,
      EligibleParticipantProvider.EligibleParticipant participant) {
    if (affinity == null) {
      return Double.NEGATIVE_INFINITY;
    }
    OptionalDouble score =
        affinity.affinityFor(request.getCallerReference(), participant.participantId());
    return score.isPresent() && Double.isFinite(score.getAsDouble())
        ? score.getAsDouble()
        : Double.NEGATIVE_INFINITY;
  }

  private void continueWhenGroupResolved(ListeningRequest request, Instant now) {
    if (!"WAITING".equals(request.getStatus())
        || !proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING").isEmpty()) {
      return;
    }
    matchNext(request, now);
  }

  private void makeUnassigned(ListeningRequest request, Instant now) {
    if (!"WAITING".equals(request.getStatus())) {
      return;
    }
    transitions.markUnassigned(request.getId(), now);
    withdrawPending(request, now, null);
    notifications.deliver(
        request.getCallerReference(),
        eventKey(request.getId(), "unassigned"),
        NotificationResponse.Type.REQUEST_OUTCOME,
        request.getId().toString());
  }

  private void withdrawPending(ListeningRequest request, Instant at, MatchingProposal except) {
    for (MatchingProposal pending :
        proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING")) {
      if (except != null && except.getId().equals(pending.getId())) {
        continue;
      }
      if (pending.withdraw(at)) {
        proposals.save(pending);
        notifications.withdrawEvent(pending.getHelperId().toString(), pending.getEventKey());
      }
    }
  }

  private static UUID currentHelperId() {
    SecurityConfiguration.SessionPrincipal principal = SecurityConfiguration.currentSession();
    if (principal.accountId() == null
        || !"HELPER".equals(principal.role())
        || !"ORDINARY".equals(principal.mode())) {
      throw new org.springframework.security.access.AccessDeniedException(
          "A registered Helper is required");
    }
    return principal.accountId();
  }

  private static Instant min(Instant first, Instant second) {
    return first.isBefore(second) ? first : second;
  }

  private static UUID eventKey(UUID requestId, String event) {
    return UUID.nameUUIDFromBytes(
        ("listening-request:" + requestId + ":" + event).getBytes(StandardCharsets.UTF_8));
  }

  @JsonInclude(JsonInclude.Include.NON_NULL)
  public record ProposalView(
      UUID proposalId,
      UUID requestId,
      String status,
      Instant createdAt,
      List<String> categoryIds,
      String description,
      String desiredChannel,
      Instant expiresAt,
      UUID sessionId) {}

  public record ProposalDecision(UUID proposalId, String status, UUID sessionId) {}

  public static final class MatchingException extends RuntimeException {
    private final HttpStatus status;
    private final String code;

    public MatchingException(HttpStatus status, String code) {
      super(code);
      this.status = status;
      this.code = code;
    }

    public HttpStatus status() {
      return status;
    }

    public String code() {
      return code;
    }
  }
}
