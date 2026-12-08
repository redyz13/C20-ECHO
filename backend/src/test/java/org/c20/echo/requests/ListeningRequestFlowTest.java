package org.c20.echo.requests;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyCollection;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import org.c20.echo.access.AuthenticatedSession;
import org.c20.echo.access.AuthenticatedSessionRepository;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.config.SecurityConfiguration;
import org.c20.echo.matching.MatchingService;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;

class ListeningRequestFlowTest {
  private static final Instant NOW = Instant.parse("2026-11-30T10:00:00Z");
  private static final UUID ACCOUNT_ID = UUID.fromString("6b1a21ac-9653-4fcb-84eb-d15da7ca1c10");
  private static final UUID SESSION_ID = UUID.fromString("561ccda0-6c8c-4950-88f2-cf32b6c23ec1");

  private ListeningRequestRepository requests;
  private MatchingService matching;
  private ListeningRequestService service;

  @BeforeEach
  void setUp() {
    requests = mock(ListeningRequestRepository.class);
    AuthenticatedSessionRepository sessions = mock(AuthenticatedSessionRepository.class);
    SapGuestSessionRepository sapSessions = mock(SapGuestSessionRepository.class);
    matching = mock(MatchingService.class);
    when(sessions.findById(SESSION_ID))
        .thenReturn(
            Optional.of(
                new AuthenticatedSession(
                    SESSION_ID,
                    ACCOUNT_ID,
                    "digest",
                    "csrf",
                    "CALLER",
                    "ADULT",
                    "ORDINARY",
                    NOW.minusSeconds(1),
                    NOW.plusSeconds(600))));
    when(requests.findActiveForCaller(anyString(), anyCollection())).thenReturn(Optional.empty());
    ListeningRequestRepository.ListeningCategoryRow activeCategory = category("ANXIETY", "Ansia");
    when(requests.findActiveCategories()).thenReturn(List.of(activeCategory));
    when(requests.saveAndFlush(any(ListeningRequest.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));
    service =
        new ListeningRequestService(
            requests,
            sessions,
            sapSessions,
            matching,
            Clock.fixed(NOW, ZoneOffset.UTC),
            Duration.ofMinutes(10));
    SecurityConfiguration.SessionPrincipal principal =
        new SecurityConfiguration.SessionPrincipal(ACCOUNT_ID, SESSION_ID, "CALLER", "ORDINARY");
    UsernamePasswordAuthenticationToken authentication =
        new UsernamePasswordAuthenticationToken(
            principal, null, List.of(new SimpleGrantedAuthority("ROLE_CALLER")));
    org.springframework.security.core.context.SecurityContextHolder.getContext()
        .setAuthentication(authentication);
  }

  @AfterEach
  void clearSecurityContext() {
    org.springframework.security.core.context.SecurityContextHolder.clearContext();
  }

  @Test
  void acceptsExactlyFiveHundredUtf16CodeUnits() {
    ListeningRequestService.RequestStatus created = service.create(submission("x".repeat(500)));

    assertEquals("WAITING", created.status());
    verify(matching).startMatching(created.requestId());
    verify(requests)
        .saveAndFlush(
            org.mockito.ArgumentMatchers.argThat(
                request ->
                    ACCOUNT_ID.equals(request.getCallerAccountId())
                        && request.getCallerSessionId() == null));
  }

  @Test
  void rejectsFiveHundredAndOneUtf16CodeUnitsWithoutCreatingRequest() {
    ListeningRequestService.RequestException error =
        assertThrows(
            ListeningRequestService.RequestException.class,
            () -> service.create(submission("x".repeat(501))));

    assertEquals(422, error.status().value());
    assertEquals("DESCRIPTION_TOO_LONG", error.code());
    verify(requests, never()).saveAndFlush(any(ListeningRequest.class));
  }

  @Test
  void usesTheSameUtf16LengthConventionForSupplementaryCharacters() {
    assertEquals("WAITING", service.create(submission("😀".repeat(250))).status());
    assertThrows(
        ListeningRequestService.RequestException.class,
        () -> service.create(submission("😀".repeat(251))));
  }

  @Test
  void rejectsMissingCategoriesUnsupportedChannelsAndExistingRequests() {
    ListeningRequestService.RequestException missingCategory =
        assertThrows(
            ListeningRequestService.RequestException.class,
            () ->
                service.create(
                    new ListeningRequestService.RequestSubmission(List.of(), null, "CHAT")));
    assertEquals("CATEGORY_REQUIRED", missingCategory.code());

    ListeningRequestService.RequestException unsupportedChannel =
        assertThrows(
            ListeningRequestService.RequestException.class,
            () ->
                service.create(
                    new ListeningRequestService.RequestSubmission(
                        List.of("ANXIETY"), null, "VIDEO")));
    assertEquals("CHANNEL_NOT_SUPPORTED", unsupportedChannel.code());

    when(requests.findActiveForCaller(anyString(), anyCollection()))
        .thenReturn(Optional.of(request()));
    ListeningRequestService.RequestException activeRequest =
        assertThrows(
            ListeningRequestService.RequestException.class, () -> service.create(submission(null)));
    assertEquals("ACTIVE_REQUEST_EXISTS", activeRequest.code());
    verify(requests, never()).saveAndFlush(any(ListeningRequest.class));
  }

  @Test
  void stateObjectsEnforceTheLifecycleAndSapFeedbackExemption() {
    ListeningRequest ordinary = request();
    assertThrows(IllegalStateException.class, () -> ordinary.cancel(NOW));
    ordinary.submit(NOW);
    ordinary.assign(UUID.randomUUID(), UUID.randomUUID(), NOW.plusSeconds(1));
    assertEquals("IN_PROGRESS", ordinary.getStatus());
    assertThrows(IllegalStateException.class, () -> ordinary.cancel(NOW.plusSeconds(2)));
    ordinary.awaitFeedback(NOW.plusSeconds(3));
    assertEquals("AWAITING_FEEDBACK", ordinary.getStatus());
    ordinary.completeFeedback(NOW.plusSeconds(4));
    assertEquals("COMPLETED", ordinary.getStatus());
    assertThrows(IllegalStateException.class, () -> ordinary.completeFeedback(NOW.plusSeconds(5)));

    ListeningRequest sap =
        new ListeningRequest(
            UUID.randomUUID(),
            SESSION_ID.toString(),
            null,
            SESSION_ID,
            "SAP_GUEST",
            true,
            Set.of("ANXIETY"),
            null,
            "CHAT",
            NOW,
            NOW.plusSeconds(600));
    sap.submit(NOW);
    sap.assign(UUID.randomUUID(), UUID.randomUUID(), NOW.plusSeconds(1));
    sap.awaitFeedback(NOW.plusSeconds(2));
    assertEquals("COMPLETED", sap.getStatus());
    assertThrows(IllegalStateException.class, () -> sap.completeFeedback(NOW.plusSeconds(3)));
  }

  private ListeningRequest request() {
    return new ListeningRequest(
        UUID.randomUUID(),
        ACCOUNT_ID.toString(),
        ACCOUNT_ID,
        SESSION_ID,
        "ORDINARY",
        false,
        Set.of("ANXIETY"),
        null,
        "CHAT",
        NOW,
        NOW.plusSeconds(600));
  }

  private static ListeningRequestService.RequestSubmission submission(String description) {
    return new ListeningRequestService.RequestSubmission(List.of("ANXIETY"), description, "CHAT");
  }

  private static ListeningRequestRepository.ListeningCategoryRow category(
      String categoryId, String label) {
    ListeningRequestRepository.ListeningCategoryRow row =
        mock(ListeningRequestRepository.ListeningCategoryRow.class);
    when(row.getCategoryId()).thenReturn(categoryId);
    when(row.getLabel()).thenReturn(label);
    return row;
  }
}
