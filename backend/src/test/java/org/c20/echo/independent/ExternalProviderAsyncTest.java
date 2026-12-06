package org.c20.echo.independent;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Duration;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.c20.echo.integrations.EmergencyHandoverProvider;
import org.c20.echo.integrations.IdentityProvider;
import org.c20.echo.integrations.MockExternalServicesFactory;
import org.c20.echo.integrations.MockExternalServicesFactory.Outcome;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.TransactionStatus;
import org.springframework.transaction.support.SimpleTransactionStatus;
import org.springframework.transaction.support.TransactionTemplate;

class ExternalProviderAsyncTest {
  @ParameterizedTest
  @EnumSource(
      value = Outcome.class,
      names = {"SUCCESS", "ERROR", "TIMEOUT"})
  @DisplayName(
      "IV_1_28762109c3da68fc RNF_P_1 - pending provider work releases the transaction and caller")
  void providerWorkDoesNotBlock(Outcome outcome) throws Exception {
    var scheduler = Executors.newSingleThreadScheduledExecutor();
    var caller = Executors.newSingleThreadExecutor();
    var release = new CompletableFuture<Void>();
    try {
      scheduler.execute(release::join);
      var factory =
          new MockExternalServicesFactory(
              new MockExternalServicesFactory.SimulationSettings(
                  Outcome.SUCCESS,
                  Outcome.SUCCESS,
                  Outcome.SUCCESS,
                  Outcome.SUCCESS,
                  outcome,
                  Outcome.SUCCESS,
                  IdentityProvider.Role.CALLER,
                  IdentityProvider.AgeCategory.ADULT,
                  Duration.ofMillis(100),
                  outcome == Outcome.TIMEOUT ? Duration.ofSeconds(1) : Duration.ofSeconds(10)),
              scheduler);
      var manager = mock(PlatformTransactionManager.class);
      when(manager.getTransaction(any(TransactionDefinition.class)))
          .thenReturn(new SimpleTransactionStatus());
      var transaction = new TransactionTemplate(manager);
      var pending =
          caller
              .submit(
                  () ->
                      transaction.execute(status -> factory.emergencyHandoverProvider().transfer()))
              .get(3, TimeUnit.SECONDS);
      assertNotNull(pending);
      verify(manager).commit(any(TransactionStatus.class));
      assertFalse(pending.toCompletableFuture().isDone());
      assertEquals("unrelated", caller.submit(() -> "unrelated").get(3, TimeUnit.SECONDS));
      release.complete(null);
      if (outcome == Outcome.TIMEOUT) {
        assertInstanceOf(
            TimeoutException.class,
            assertThrows(
                    ExecutionException.class,
                    () -> pending.toCompletableFuture().get(3, TimeUnit.SECONDS))
                .getCause());
      } else {
        assertEquals(
            outcome == Outcome.SUCCESS
                ? EmergencyHandoverProvider.Status.CONFIRMED
                : EmergencyHandoverProvider.Status.ERROR,
            pending.toCompletableFuture().get(3, TimeUnit.SECONDS).status());
      }
    } finally {
      release.complete(null);
      caller.shutdownNow();
      scheduler.shutdownNow();
    }
  }
}
