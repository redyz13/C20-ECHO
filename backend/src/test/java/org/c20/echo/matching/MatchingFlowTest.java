package org.c20.echo.matching;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.OptionalDouble;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import org.c20.echo.communication.ListeningSessionContext;
import org.c20.echo.communication.ListeningSessionRepository;
import org.c20.echo.communication.SessionInitiationService;
import org.c20.echo.communication.SessionStateEventPublisher;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.feedback.FeedbackAffinityProvider;
import org.c20.echo.helpers.Availability;
import org.c20.echo.helpers.AvailabilityRepository;
import org.c20.echo.helpers.Qualification;
import org.c20.echo.helpers.QualificationRepository;
import org.c20.echo.notifications.NotificationResponse;
import org.c20.echo.notifications.NotificationService;
import org.c20.echo.requests.ListeningRequest;
import org.c20.echo.requests.ListeningRequestRepository;
import org.c20.echo.requests.RequestTransitionService;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;

class MatchingFlowTest {
  private static final Instant NOW = Instant.parse("2026-11-30T12:00:00Z");
  private static final Clock CLOCK = Clock.fixed(NOW, ZoneOffset.UTC);
  private static final UUID CALLER_ID = UUID.fromString("ed4b31da-7ecb-4aaf-bc04-0d8c800a8233");
  private static final UUID CALLER_SESSION =
      UUID.fromString("2833a8ee-bc65-4367-a731-955596b1ab5b");
  private static final UUID HELPER_ID = UUID.fromString("f0c041d7-fc4e-4eab-b1ed-605cc93da0a8");

  @AfterEach
  void clearSecurityContext() {
    org.springframework.security.core.context.SecurityContextHolder.clearContext();
  }

  @Test
  void selectsThreeEligibleHelpersByAffinityThenStableIdentifier() {
    ListeningRequest request = waitingRequest("ORDINARY", CALLER_ID.toString(), false);
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    EligibleParticipantProvider participants = mock(EligibleParticipantProvider.class);
    ObjectProvider<FeedbackAffinityProvider> affinityProviders = mock(ObjectProvider.class);
    FeedbackAffinityProvider affinity = mock(FeedbackAffinityProvider.class);
    RequestTransitionService transitions = mock(RequestTransitionService.class);
    SessionInitiationService initiation = mock(SessionInitiationService.class);
    ListeningSessionRepository sessions = mock(ListeningSessionRepository.class);
    NotificationService notifications = mock(NotificationService.class);
    UUID highAffinity = UUID.fromString("00000000-0000-0000-0000-000000000004");
    UUID second = UUID.fromString("00000000-0000-0000-0000-000000000002");
    UUID third = UUID.fromString("00000000-0000-0000-0000-000000000003");
    UUID last = UUID.fromString("00000000-0000-0000-0000-000000000001");
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findAllByRequestIdAndStatus(eq(request.getId()), any())).thenReturn(List.of());
    when(participants.findEligible(any()))
        .thenReturn(
            CompletableFuture.completedFuture(
                List.of(
                    participant(highAffinity),
                    participant(second),
                    participant(third),
                    participant(last))));
    when(affinityProviders.getIfAvailable()).thenReturn(affinity);
    when(affinity.affinityFor(request.getCallerReference(), highAffinity.toString()))
        .thenReturn(OptionalDouble.of(10.0));
    when(affinity.affinityFor(request.getCallerReference(), second.toString()))
        .thenReturn(OptionalDouble.of(3.0));
    when(affinity.affinityFor(request.getCallerReference(), third.toString()))
        .thenReturn(OptionalDouble.of(2.0));
    when(affinity.affinityFor(request.getCallerReference(), last.toString()))
        .thenReturn(OptionalDouble.empty());

    matching(
            requests,
            proposals,
            participants,
            affinityProviders,
            transitions,
            initiation,
            sessions,
            notifications,
            CLOCK)
        .startMatching(request.getId());

    ArgumentCaptor<Iterable<MatchingProposal>> group = ArgumentCaptor.forClass(Iterable.class);
    verify(proposals).saveAll(group.capture());
    List<UUID> selected =
        new ArrayList<>(
            java.util.stream.StreamSupport.stream(group.getValue().spliterator(), false)
                .map(MatchingProposal::getHelperId)
                .toList());
    assertEquals(List.of(highAffinity, second, third), selected);
    assertEquals(NOW.plusSeconds(30), request.getProposalDeadline());
    verify(notifications, times(3))
        .deliver(any(), any(), eq(NotificationResponse.Type.MATCHING_PROPOSAL), any());
  }

  @Test
  void firstAcceptanceIsIdempotentAndSameTickCancellationWithdrawsIt() {
    ListeningRequest request = waitingRequest("ORDINARY", CALLER_ID.toString(), false);
    MatchingProposal proposal = proposal(request);
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    EligibleParticipantProvider participants = mock(EligibleParticipantProvider.class);
    ObjectProvider<FeedbackAffinityProvider> affinityProviders = mock(ObjectProvider.class);
    ListeningSessionRepository sessions = mock(ListeningSessionRepository.class);
    NotificationService notifications = mock(NotificationService.class);
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findById(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findForUpdate(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findByRequestIdAndHelperId(request.getId(), HELPER_ID))
        .thenReturn(Optional.of(proposal));
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING")).thenReturn(List.of());
    when(sessions.save(any(ListeningSessionContext.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));
    when(participants.findEligible(any()))
        .thenReturn(CompletableFuture.completedFuture(List.of()))
        .thenReturn(CompletableFuture.completedFuture(List.of(participant(HELPER_ID))));
    RequestTransitionService transitions =
        new RequestTransitionService(
            requests, sessions, mock(SessionStateEventPublisher.class), CLOCK);
    MatchingService matching =
        matching(
            requests,
            proposals,
            participants,
            affinityProviders,
            transitions,
            new SessionInitiationService(sessions, CLOCK),
            sessions,
            notifications,
            CLOCK);
    authenticateHelper();

    var unavailable =
        assertThrows(
            MatchingService.MatchingException.class, () -> matching.accept(proposal.getId()));
    assertEquals("HELPER_NO_LONGER_ELIGIBLE", unavailable.code());
    verify(sessions, never()).save(any(ListeningSessionContext.class));

    MatchingService.ProposalDecision first = matching.accept(proposal.getId());
    MatchingService.ProposalDecision retry = matching.accept(proposal.getId());

    assertEquals(first.sessionId(), retry.sessionId());
    assertEquals("IN_PROGRESS", request.getStatus());
    assertEquals("ACCEPTED", proposal.getStatus());
    verify(sessions, times(1)).save(any(ListeningSessionContext.class));
    verify(notifications)
        .deliver(
            eq(request.getCallerReference()),
            any(UUID.class),
            eq(NotificationResponse.Type.REQUEST_OUTCOME),
            eq(request.getId().toString()));

    matching.cancelForCaller(request.getId(), request.getCallerReference());

    assertEquals("CANCELLED", request.getStatus());
    assertEquals("WITHDRAWN", proposal.getStatus());
    assertNull(request.getSessionId());
    verify(sessions).deleteById(first.sessionId());
    verify(notifications)
        .withdrawEvent(request.getCallerReference(), eventKey(request.getId(), "assigned"));
    assertThrows(MatchingService.MatchingException.class, () -> matching.accept(proposal.getId()));
  }

  @Test
  void cancellationBeforeAcceptanceWithdrawsProposalAndRejectsLateAcceptance() {
    ListeningRequest request = waitingRequest("ORDINARY", CALLER_ID.toString(), false);
    MatchingProposal proposal = proposal(request);
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    ListeningSessionRepository sessions = mock(ListeningSessionRepository.class);
    NotificationService notifications = mock(NotificationService.class);
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findById(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findForUpdate(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING"))
        .thenReturn(List.of(proposal));
    RequestTransitionService transitions =
        new RequestTransitionService(
            requests, sessions, mock(SessionStateEventPublisher.class), CLOCK);
    MatchingService matching =
        matching(
            requests,
            proposals,
            mock(EligibleParticipantProvider.class),
            mock(ObjectProvider.class),
            transitions,
            mock(SessionInitiationService.class),
            sessions,
            notifications,
            CLOCK);
    authenticateHelper();

    matching.cancelForCaller(request.getId(), request.getCallerReference());

    assertEquals("CANCELLED", request.getStatus());
    assertEquals("WITHDRAWN", proposal.getStatus());
    assertThrows(MatchingService.MatchingException.class, () -> matching.accept(proposal.getId()));
    verify(notifications).withdrawEvent(HELPER_ID.toString(), proposal.getEventKey());
  }

  @Test
  void rejectedHelperIsExcludedWhenMatchingContinues() {
    ListeningRequest request = waitingRequest("ORDINARY", CALLER_ID.toString(), false);
    MatchingProposal proposal = proposal(request);
    UUID alternateHelper = UUID.fromString("00000000-0000-0000-0000-000000000005");
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    EligibleParticipantProvider participants = mock(EligibleParticipantProvider.class);
    NotificationService notifications = mock(NotificationService.class);
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findById(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findForUpdate(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING")).thenReturn(List.of());
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "REJECTED"))
        .thenReturn(List.of(proposal));
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "WITHDRAWN")).thenReturn(List.of());
    when(participants.findEligible(any()))
        .thenReturn(
            CompletableFuture.completedFuture(
                List.of(participant(HELPER_ID), participant(alternateHelper))));
    MatchingService matching =
        matching(
            requests,
            proposals,
            participants,
            mock(ObjectProvider.class),
            mock(RequestTransitionService.class),
            mock(SessionInitiationService.class),
            mock(ListeningSessionRepository.class),
            notifications,
            CLOCK);
    authenticateHelper();

    matching.reject(proposal.getId());

    ArgumentCaptor<Iterable<MatchingProposal>> group = ArgumentCaptor.forClass(Iterable.class);
    verify(proposals).saveAll(group.capture());
    List<UUID> proposedHelpers =
        java.util.stream.StreamSupport.stream(group.getValue().spliterator(), false)
            .map(MatchingProposal::getHelperId)
            .toList();
    assertEquals(List.of(alternateHelper), proposedHelpers);
    assertEquals("REJECTED", proposal.getStatus());
  }

  @Test
  void timedOutHelperIsExcludedFromTheNextProposalGroup() {
    ListeningRequest request = waitingRequest("ORDINARY", CALLER_ID.toString(), false);
    MatchingProposal proposal = proposal(request);
    UUID alternateHelper = UUID.fromString("00000000-0000-0000-0000-000000000005");
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    EligibleParticipantProvider participants = mock(EligibleParticipantProvider.class);
    NotificationService notifications = mock(NotificationService.class);
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findExpired(any())).thenReturn(List.of(proposal));
    when(proposals.findForUpdate(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING")).thenReturn(List.of());
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "REJECTED")).thenReturn(List.of());
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "WITHDRAWN"))
        .thenReturn(List.of(proposal));
    when(requests.findWaitingPastOverallDeadline(any())).thenReturn(List.of());
    when(requests.findWaitingWithStaleCaller(any())).thenReturn(List.of());
    when(participants.findEligible(any()))
        .thenReturn(
            CompletableFuture.completedFuture(
                List.of(participant(HELPER_ID), participant(alternateHelper))));
    Clock timeoutClock = Clock.offset(CLOCK, Duration.ofSeconds(30));
    MatchingService matching =
        matching(
            requests,
            proposals,
            participants,
            mock(ObjectProvider.class),
            mock(RequestTransitionService.class),
            mock(SessionInitiationService.class),
            mock(ListeningSessionRepository.class),
            notifications,
            timeoutClock);

    matching.expireDueWork();

    ArgumentCaptor<Iterable<MatchingProposal>> group = ArgumentCaptor.forClass(Iterable.class);
    verify(proposals).saveAll(group.capture());
    List<UUID> proposedHelpers =
        java.util.stream.StreamSupport.stream(group.getValue().spliterator(), false)
            .map(MatchingProposal::getHelperId)
            .toList();
    assertEquals(List.of(alternateHelper), proposedHelpers);
    assertEquals("WITHDRAWN", proposal.getStatus());
  }

  @Test
  void rejectsUnauthorizedCancellationAndCancellationAfterAnEarlierTick() {
    ListeningRequest request = waitingRequest("ORDINARY", CALLER_ID.toString(), false);
    MatchingProposal proposal = proposal(request);
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    EligibleParticipantProvider participants = mock(EligibleParticipantProvider.class);
    ObjectProvider<FeedbackAffinityProvider> affinityProviders = mock(ObjectProvider.class);
    ListeningSessionRepository sessions = mock(ListeningSessionRepository.class);
    NotificationService notifications = mock(NotificationService.class);
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findById(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findForUpdate(proposal.getId())).thenReturn(Optional.of(proposal));
    when(proposals.findAllByRequestIdAndStatus(request.getId(), "PENDING")).thenReturn(List.of());
    when(sessions.save(any(ListeningSessionContext.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));
    when(participants.findEligible(any()))
        .thenReturn(CompletableFuture.completedFuture(List.of(participant(HELPER_ID))));
    RequestTransitionService transitions =
        new RequestTransitionService(
            requests, sessions, mock(SessionStateEventPublisher.class), CLOCK);
    MatchingService matching =
        matching(
            requests,
            proposals,
            participants,
            affinityProviders,
            transitions,
            new SessionInitiationService(sessions, CLOCK),
            sessions,
            notifications,
            CLOCK);
    authenticateHelper();
    matching.accept(proposal.getId());

    assertThrows(
        RequestTransitionService.RequestNotFoundException.class,
        () -> matching.cancelForCaller(request.getId(), "another-caller"));
    MatchingService laterMatching =
        matching(
            requests,
            proposals,
            participants,
            affinityProviders,
            transitions,
            new SessionInitiationService(sessions, CLOCK),
            sessions,
            notifications,
            Clock.offset(CLOCK, Duration.ofSeconds(1)));
    assertThrows(
        MatchingService.MatchingException.class,
        () -> laterMatching.cancelForCaller(request.getId(), request.getCallerReference()));
    assertEquals("IN_PROGRESS", request.getStatus());
    assertNotEquals("CANCELLED", request.getStatus());
    verify(sessions, never()).deleteById(any());
  }

  @Test
  void filtersQualificationsAvailabilityMinorEligibilityAndBusyHelpers() {
    QualificationRepository qualifications = mock(QualificationRepository.class);
    AvailabilityRepository availability = mock(AvailabilityRepository.class);
    ListeningSessionRepository sessions = mock(ListeningSessionRepository.class);
    UUID eligible = UUID.fromString("00000000-0000-0000-0000-000000000001");
    UUID notMinorQualified = UUID.fromString("00000000-0000-0000-0000-000000000002");
    UUID outsideAvailability = UUID.fromString("00000000-0000-0000-0000-000000000003");
    UUID busy = UUID.fromString("00000000-0000-0000-0000-000000000004");
    when(qualifications.findAllByActiveTrueAndPartnerVerifiedTrueAndQualificationCode("ANXIETY"))
        .thenReturn(
            List.of(
                qualification(eligible, true),
                qualification(notMinorQualified, false),
                qualification(outsideAvailability, true),
                qualification(busy, true)));
    List<Availability> slots =
        List.of(
            slot(eligible, "11:00", "13:00"),
            slot(notMinorQualified, "11:00", "13:00"),
            slot(outsideAvailability, "08:00", "09:00"),
            slot(busy, "11:00", "13:00"));
    when(availability.findAllByHelperIdIn(any()))
        .thenAnswer(
            invocation -> {
              List<UUID> helperIds = invocation.getArgument(0);
              return slots.stream().filter(slot -> helperIds.contains(slot.getHelperId())).toList();
            });
    when(sessions.findActiveHelperIds(any())).thenReturn(List.of(busy));
    DatabaseEligibleParticipantProvider provider =
        new DatabaseEligibleParticipantProvider(qualifications, availability, sessions, CLOCK);

    List<EligibleParticipantProvider.EligibleParticipant> result =
        provider
            .findEligible(
                new EligibleParticipantProvider.EligibilityCriteria(
                    UUID.randomUUID().toString(), List.of("ANXIETY"), true, NOW))
            .toCompletableFuture()
            .join();

    assertEquals(
        List.of(eligible.toString()),
        result.stream()
            .map(EligibleParticipantProvider.EligibleParticipant::participantId)
            .toList(),
        "Unexpected eligible Helper; candidate IDs: "
            + eligible
            + ", "
            + notMinorQualified
            + ", "
            + outsideAvailability
            + ", "
            + busy);
  }

  @Test
  void safeAccessPathDoesNotConsultFeedbackAffinity() {
    ListeningRequest request = waitingRequest("SAP_GUEST", CALLER_SESSION.toString(), true);
    ListeningRequestRepository requests = mock(ListeningRequestRepository.class);
    MatchingProposalRepository proposals = mock(MatchingProposalRepository.class);
    EligibleParticipantProvider participants = mock(EligibleParticipantProvider.class);
    ObjectProvider<FeedbackAffinityProvider> affinityProviders = mock(ObjectProvider.class);
    NotificationService notifications = mock(NotificationService.class);
    when(requests.findForUpdate(request.getId())).thenReturn(Optional.of(request));
    when(proposals.findAllByRequestIdAndStatus(eq(request.getId()), any())).thenReturn(List.of());
    when(participants.findEligible(any()))
        .thenReturn(CompletableFuture.completedFuture(List.of(participant(UUID.randomUUID()))));

    matching(
            requests,
            proposals,
            participants,
            affinityProviders,
            mock(RequestTransitionService.class),
            mock(SessionInitiationService.class),
            mock(ListeningSessionRepository.class),
            notifications,
            CLOCK)
        .startMatching(request.getId());

    verify(affinityProviders, never()).getIfAvailable();
  }

  private static MatchingService matching(
      ListeningRequestRepository requests,
      MatchingProposalRepository proposals,
      EligibleParticipantProvider participants,
      ObjectProvider<FeedbackAffinityProvider> affinityProviders,
      RequestTransitionService transitions,
      SessionInitiationService initiation,
      ListeningSessionRepository sessions,
      NotificationService notifications,
      Clock clock) {
    return new MatchingService(
        requests,
        proposals,
        participants,
        affinityProviders,
        transitions,
        initiation,
        sessions,
        notifications,
        clock,
        Duration.ofSeconds(30),
        3);
  }

  private static void authenticateHelper() {
    SecurityConfiguration.SessionPrincipal principal =
        new SecurityConfiguration.SessionPrincipal(
            HELPER_ID, UUID.randomUUID(), "HELPER", "ORDINARY");
    org.springframework.security.core.context.SecurityContextHolder.getContext()
        .setAuthentication(
            new UsernamePasswordAuthenticationToken(
                principal, null, List.of(new SimpleGrantedAuthority("ROLE_HELPER"))));
  }

  private static ListeningRequest waitingRequest(
      String mode, String callerReference, boolean minor) {
    UUID accountId = "ORDINARY".equals(mode) ? UUID.fromString(callerReference) : null;
    UUID sessionId = "SAP_GUEST".equals(mode) ? UUID.fromString(callerReference) : null;
    ListeningRequest request =
        new ListeningRequest(
            UUID.randomUUID(),
            callerReference,
            accountId,
            sessionId,
            mode,
            minor,
            java.util.Set.of("ANXIETY", "LONELINESS"),
            null,
            "CHAT",
            NOW,
            NOW.plusSeconds(600));
    request.submit(NOW);
    return request;
  }

  private static MatchingProposal proposal(ListeningRequest request) {
    return new MatchingProposal(
        UUID.randomUUID(), request.getId(), HELPER_ID, NOW, NOW.plusSeconds(30), UUID.randomUUID());
  }

  private static EligibleParticipantProvider.EligibleParticipant participant(UUID id) {
    return new EligibleParticipantProvider.EligibleParticipant(id.toString());
  }

  private static UUID eventKey(UUID requestId, String event) {
    return UUID.nameUUIDFromBytes(
        ("listening-request:" + requestId + ":" + event)
            .getBytes(java.nio.charset.StandardCharsets.UTF_8));
  }

  private static Qualification qualification(UUID helperId, boolean acceptsMinor) {
    return new Qualification(UUID.randomUUID(), helperId, "ANXIETY", true, true, acceptsMinor, NOW);
  }

  private static Availability slot(UUID helperId, String start, String end) {
    return new Availability(
        UUID.randomUUID(),
        helperId,
        java.time.DayOfWeek.MONDAY,
        java.time.LocalTime.parse(start),
        java.time.LocalTime.parse(end),
        "UTC");
  }
}
