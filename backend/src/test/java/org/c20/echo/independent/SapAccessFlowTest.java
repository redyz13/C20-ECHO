package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import jakarta.servlet.http.Cookie;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Optional;
import java.util.UUID;
import org.c20.echo.access.AccessService;
import org.c20.echo.access.SapAccessController;
import org.c20.echo.access.SapAccessService;
import org.c20.echo.access.SapAdmission;
import org.c20.echo.access.SapAdmissionRepository;
import org.c20.echo.access.SapDevicePolicy;
import org.c20.echo.access.SapGuestSession;
import org.c20.echo.access.SapGuestSessionRepository;
import org.c20.echo.access.SapInstallation;
import org.c20.echo.access.SapInstallationRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.SimpleTransactionStatus;

@ExtendWith(MockitoExtension.class)
class SapAccessFlowTest {
  private static final Instant NOW = Instant.parse("2026-11-30T12:00:00Z");
  private static final String INSTALLATION_CREDENTIAL = "C".repeat(43);
  private static final UUID DEVICE_2 = UUID.fromString("00000000-0000-4000-8000-000000000002");
  private static final UUID DEVICE_3 = UUID.fromString("00000000-0000-4000-8000-000000000003");
  private static final UUID DEVICE_23 = UUID.fromString("00000000-0000-4000-8000-000000000023");

  @Mock private SapInstallationRepository installations;
  @Mock private SapAdmissionRepository admissions;
  @Mock private SapGuestSessionRepository sessions;

  private SapAccessService service;
  private MockMvc mockMvc;

  @BeforeEach
  void setUp() {
    service =
        new SapAccessService(
            installations,
            admissions,
            sessions,
            new SapDevicePolicy(3, Duration.ofHours(24)),
            Clock.fixed(NOW, ZoneOffset.UTC),
            new NoOpTransactionManager());
    mockMvc = MockMvcBuilders.standaloneSetup(new SapAccessController(service, "")).build();
  }

  @Test
  @DisplayName("TC_2.5: inhibited device is denied and the Caller receives the negative result")
  void inhibitedInstallationIsDenied() throws Exception {
    SapInstallation installation = installation(DEVICE_3);
    installation.inhibit(NOW.minusSeconds(60));
    when(installations.findByCredentialDigestForUpdate(anyString()))
        .thenReturn(Optional.of(installation));

    admissionRequest(DEVICE_3)
        .andExpect(status().isForbidden())
        .andExpect(jsonPath("$.code").value("SAP_ACCESS_DENIED"));

    verify(admissions, never()).save(any(SapAdmission.class));
    verify(sessions, never()).save(any(SapGuestSession.class));
  }

  @Test
  @DisplayName("TC_2.6: exhausted usage limit blocks SAP and informs the Caller")
  void exhaustedQuotaIsDenied() throws Exception {
    SapInstallation installation = installation(DEVICE_2);
    when(installations.findByCredentialDigestForUpdate(anyString()))
        .thenReturn(Optional.of(installation));
    when(admissions.findByInstallationIdAndIdempotencyKeyDigest(any(UUID.class), anyString()))
        .thenReturn(Optional.empty());
    when(admissions.countByInstallationIdAndAdmittedAtAfter(
            DEVICE_2, NOW.minus(Duration.ofHours(24))))
        .thenReturn(3L);

    admissionRequest(DEVICE_2)
        .andExpect(status().isTooManyRequests())
        .andExpect(jsonPath("$.code").value("SAP_QUOTA_EXCEEDED"));

    verify(admissions, never()).save(any(SapAdmission.class));
    verify(sessions, never()).save(any(SapGuestSession.class));
  }

  @Test
  @DisplayName("TC_2.7: eligible Caller is admitted as a guest and one use is recorded")
  void belowQuotaCreatesGuestSessionAndRecordsUse() throws Exception {
    SapInstallation installation = installation(DEVICE_23);
    when(installations.findByCredentialDigestForUpdate(anyString()))
        .thenReturn(Optional.of(installation));
    when(admissions.findByInstallationIdAndIdempotencyKeyDigest(any(UUID.class), anyString()))
        .thenReturn(Optional.empty());
    when(admissions.countByInstallationIdAndAdmittedAtAfter(
            DEVICE_23, NOW.minus(Duration.ofHours(24))))
        .thenReturn(2L);
    when(sessions.save(any(SapGuestSession.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));
    when(admissions.save(any(SapAdmission.class)))
        .thenAnswer(invocation -> invocation.getArgument(0));

    admissionRequest(DEVICE_23)
        .andExpect(status().isCreated())
        .andExpect(jsonPath("$.status").value("ADMITTED"))
        .andExpect(jsonPath("$.session.role").value("CALLER"))
        .andExpect(jsonPath("$.session.authenticated").value(true))
        .andExpect(jsonPath("$.session.mode").value("SAP_GUEST"))
        .andExpect(jsonPath("$.session.ageCategory").value("MINOR"));

    ArgumentCaptor<SapGuestSession> sessionCaptor = ArgumentCaptor.forClass(SapGuestSession.class);
    ArgumentCaptor<SapAdmission> admissionCaptor = ArgumentCaptor.forClass(SapAdmission.class);
    verify(sessions, times(1)).save(sessionCaptor.capture());
    verify(admissions, times(1)).save(admissionCaptor.capture());
    assertEquals(DEVICE_23, sessionCaptor.getValue().getInstallationId());
    assertEquals(DEVICE_23, admissionCaptor.getValue().getInstallationId());
    assertEquals(sessionCaptor.getValue().getId(), admissionCaptor.getValue().getSessionId());
    assertEquals(NOW, admissionCaptor.getValue().getAdmittedAt());
  }

  private org.springframework.test.web.servlet.ResultActions admissionRequest(UUID idempotencyKey)
      throws Exception {
    return mockMvc.perform(
        post("/api/v1/sap/admissions")
            .cookie(new Cookie("echo-sap-installation", INSTALLATION_CREDENTIAL))
            .header("Idempotency-Key", idempotencyKey)
            .contentType(MediaType.APPLICATION_JSON)
            .content(
                "{\"declaredAgeCategory\":\"AGE_14_TO_17\","
                    + "\"parentInvolvementProblematic\":true,"
                    + "\"consentAccepted\":true,"
                    + "\"consentVersion\":\""
                    + AccessService.NOTICE_VERSION
                    + "\"}"));
  }

  private SapInstallation installation(UUID id) {
    return new SapInstallation(id, "synthetic-credential-digest", NOW.minus(Duration.ofDays(1)));
  }

  private static final class NoOpTransactionManager implements PlatformTransactionManager {
    @Override
    public TransactionStatus getTransaction(TransactionDefinition definition) {
      return new SimpleTransactionStatus();
    }

    @Override
    public void commit(TransactionStatus status) {}

    @Override
    public void rollback(TransactionStatus status) {}
  }
}
