package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotSame;
import static org.junit.jupiter.api.Assertions.assertSame;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.time.Duration;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import org.c20.echo.integrations.EmergencyHandoverProvider;
import org.c20.echo.integrations.ExternalServicesFactory;
import org.c20.echo.integrations.GeolocationProvider;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.c20.echo.integrations.PartnerQualificationProvider;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;
import org.springframework.core.env.MapPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.SimpleTransactionStatus;
import org.springframework.transaction.support.TransactionTemplate;

class ExternalServiceFactoryTest {
  private final ScheduledExecutorService scheduler = new ScheduledThreadPoolExecutor(2);

  @AfterEach
  void stopScheduler() {
    scheduler.shutdownNow();
  }

  @Test
  @DisplayName(
      "IV_1_8530d1b8518a7317 RNF_I_1 - one factory supplies all four stable interface products")
  void configuredFactorySuppliesAConsistentProductFamily() {
    ExternalServicesFactory factory =
        new MockExternalServicesFactory(
            settings(
                MockExternalServicesFactory.Outcome.SUCCESS, Duration.ZERO, Duration.ofSeconds(1)),
            scheduler);

    IdentityProvider identity = factory.identityProvider();
    PartnerQualificationProvider partner = factory.partnerQualificationProvider();
    EmergencyHandoverProvider emergency = factory.emergencyHandoverProvider();
    GeolocationProvider geolocation = factory.geolocationProvider();

    assertSame(identity, factory.identityProvider());
    assertSame(partner, factory.partnerQualificationProvider());
    assertSame(emergency, factory.emergencyHandoverProvider());
    assertSame(geolocation, factory.geolocationProvider());
    assertTrue(identity instanceof IdentityProvider);
    assertTrue(partner instanceof PartnerQualificationProvider);
    assertTrue(emergency instanceof EmergencyHandoverProvider);
    assertTrue(geolocation instanceof GeolocationProvider);
  }

  @Test
  @DisplayName(
      "IV_1_8530d1b8518a7317 RNF_I_1 - a substitute factory remains usable through the same product interfaces")
  void replacementProductsRequireNoConcreteProviderReferences() throws Exception {
    ExternalServicesFactory replacement =
        new ExternalServicesFactory() {
          private final IdentityProvider identity =
              new IdentityProvider() {
                @Override
                public CompletionStage<AuthenticationResult> authenticate() {
                  return CompletableFuture.completedFuture(
                      new AuthenticationResult(
                          true, "synthetic-identity", Role.CALLER, AgeCategory.ADULT));
                }

                @Override
                public CompletionStage<ParentalAuthorizationResult> verifyParentalAuthorization() {
                  return CompletableFuture.completedFuture(new ParentalAuthorizationResult(true));
                }
              };
          private final PartnerQualificationProvider partner =
              role ->
                  CompletableFuture.completedFuture(
                      new PartnerQualificationProvider.QualificationResult(true));
          private final EmergencyHandoverProvider emergency =
              () ->
                  CompletableFuture.completedFuture(
                      new EmergencyHandoverProvider.HandoverResult(
                          EmergencyHandoverProvider.Status.CONFIRMED));
          private final GeolocationProvider geolocation =
              () ->
                  CompletableFuture.completedFuture(
                      Optional.of(new GeolocationProvider.SimulatedLocation("SYNTHETIC")));

          @Override
          public IdentityProvider identityProvider() {
            return identity;
          }

          @Override
          public PartnerQualificationProvider partnerQualificationProvider() {
            return partner;
          }

          @Override
          public EmergencyHandoverProvider emergencyHandoverProvider() {
            return emergency;
          }

          @Override
          public GeolocationProvider geolocationProvider() {
            return geolocation;
          }
        };

    assertNotSame(MockExternalServicesFactory.class, replacement.getClass());
    assertTrue(
        replacement
            .identityProvider()
            .authenticate()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS)
            .authenticated());
    assertTrue(
        replacement
            .partnerQualificationProvider()
            .verify(PartnerQualificationProvider.QualificationRole.HELPER)
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS)
            .qualified());
    assertEquals(
        EmergencyHandoverProvider.Status.CONFIRMED,
        replacement
            .emergencyHandoverProvider()
            .transfer()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS)
            .status());
    assertTrue(
        replacement
            .geolocationProvider()
            .locate()
            .toCompletableFuture()
            .get(1, TimeUnit.SECONDS)
            .orElseThrow()
            .regionCode()
            .startsWith("SYN"));
  }

  @Test
  @DisplayName(
      "IV_1_28762109c3da68fc RNF_P_1 - delayed provider work is asynchronous and does not hold its transaction boundary")
  void delayedExternalOperationReturnsBeforeCompletionAndAllowsUnrelatedWork() throws Exception {
    ExternalServicesFactory factory =
        new MockExternalServicesFactory(
            settings(
                MockExternalServicesFactory.Outcome.SUCCESS,
                Duration.ofMillis(250),
                Duration.ofSeconds(2)),
            scheduler);
    PlatformTransactionManager transactionManager = mock(PlatformTransactionManager.class);
    when(transactionManager.getTransaction(any(TransactionDefinition.class)))
        .thenReturn(new SimpleTransactionStatus());
    AtomicBoolean transactionCommitted = new AtomicBoolean();
    doAnswer(
            invocation -> {
              transactionCommitted.set(true);
              return null;
            })
        .when(transactionManager)
        .commit(any(TransactionStatus.class));

    CompletionStage<EmergencyHandoverProvider.HandoverResult> delayed =
        new TransactionTemplate(transactionManager)
            .execute(status -> factory.emergencyHandoverProvider().transfer());

    assertTrue(transactionCommitted.get());
    assertFalse(delayed.toCompletableFuture().isDone());

    try (ExecutorService unrelatedExecutor = Executors.newSingleThreadExecutor()) {
      assertEquals(
          "unrelated",
          CompletableFuture.supplyAsync(() -> "unrelated", unrelatedExecutor)
              .get(1, TimeUnit.SECONDS));
    }
    assertEquals(
        EmergencyHandoverProvider.Status.CONFIRMED,
        delayed.toCompletableFuture().get(1, TimeUnit.SECONDS).status());
  }

  @Test
  @DisplayName(
      "IV_1_28762109c3da68fc RNF_P_1 - failed external work remains asynchronous and unrelated work proceeds")
  void failedExternalOperationDoesNotBlockUnrelatedWork() throws Exception {
    ExternalServicesFactory factory =
        new MockExternalServicesFactory(
            settings(
                MockExternalServicesFactory.Outcome.ERROR,
                Duration.ofMillis(200),
                Duration.ofSeconds(2)),
            scheduler);

    CompletionStage<EmergencyHandoverProvider.HandoverResult> failed =
        factory.emergencyHandoverProvider().transfer();

    assertFalse(failed.toCompletableFuture().isDone());
    assertEquals(
        "unrelated", CompletableFuture.supplyAsync(() -> "unrelated").get(1, TimeUnit.SECONDS));
    assertEquals(
        EmergencyHandoverProvider.Status.ERROR,
        failed.toCompletableFuture().get(1, TimeUnit.SECONDS).status());
  }

  @Test
  @DisplayName(
      "IV_1_28762109c3da68fc RNF_P_1 - timed-out external work remains asynchronous and unrelated work proceeds")
  void timedOutExternalOperationDoesNotBlockUnrelatedWork() throws Exception {
    ExternalServicesFactory factory =
        new MockExternalServicesFactory(
            settings(
                MockExternalServicesFactory.Outcome.TIMEOUT, Duration.ZERO, Duration.ofMillis(250)),
            scheduler);

    CompletionStage<EmergencyHandoverProvider.HandoverResult> timedOut =
        factory.emergencyHandoverProvider().transfer();

    assertFalse(timedOut.toCompletableFuture().isDone());
    assertEquals(
        "unrelated", CompletableFuture.supplyAsync(() -> "unrelated").get(1, TimeUnit.SECONDS));
    assertThrows(
        java.util.concurrent.ExecutionException.class,
        () -> timedOut.toCompletableFuture().get(1, TimeUnit.SECONDS));
  }

  private MockExternalServicesFactory.SimulationSettings settings(
      MockExternalServicesFactory.Outcome outcome, Duration delay, Duration timeout) {
    return new MockExternalServicesFactory.SimulationSettings(
        outcome,
        outcome,
        outcome,
        outcome,
        outcome,
        outcome,
        IdentityProvider.Role.CALLER,
        IdentityProvider.AgeCategory.ADULT,
        delay,
        timeout);
  }

  @Test
  @DisplayName("IV_1_8530d1b8518a7317 RNF_I_1 - configured factory injection")
  void configuredContextInjectsFactoryIntoConsumer() throws Exception {
    try (var context = new AnnotationConfigApplicationContext()) {
      var sources = context.getEnvironment().getPropertySources();
      sources.remove("systemProperties");
      sources.remove("systemEnvironment");
      sources.addFirst(
          new MapPropertySource("synthetic", Map.of("echo.simulation.identity-role", "HELPER")));
      context.register(
          MockExternalServicesFactory.FactoryConfiguration.class, InterfaceConsumer.class);
      context.refresh();
      assertEquals(1, context.getBeansOfType(ExternalServicesFactory.class).size());
      ExternalServicesFactory factory = context.getBean(InterfaceConsumer.class).factory();
      assertSame(context.getBean(ExternalServicesFactory.class), factory);
      IdentityProvider identity = factory.identityProvider();
      PartnerQualificationProvider partner = factory.partnerQualificationProvider();
      EmergencyHandoverProvider emergency = factory.emergencyHandoverProvider();
      GeolocationProvider geo = factory.geolocationProvider();
      var identityResult = identity.authenticate().toCompletableFuture().get(2, TimeUnit.SECONDS);
      assertTrue(identityResult.authenticated());
      assertEquals(IdentityProvider.Role.HELPER, identityResult.role());
      var qualification = partner.verify(PartnerQualificationProvider.QualificationRole.HELPER);
      assertTrue(qualification.toCompletableFuture().get(2, TimeUnit.SECONDS).qualified());
      var handover = emergency.transfer().toCompletableFuture().get(2, TimeUnit.SECONDS);
      assertEquals(EmergencyHandoverProvider.Status.CONFIRMED, handover.status());
      var location = geo.locate().toCompletableFuture().get(2, TimeUnit.SECONDS).orElseThrow();
      assertEquals("TEST", location.regionCode());
    }
  }

  record InterfaceConsumer(ExternalServicesFactory factory) {}
}
