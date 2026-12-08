package org.c20.echo.integrations;

import java.time.Duration;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.Semaphore;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Supplier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

public class MockExternalServicesFactory implements ExternalServicesFactory {
  private final Semaphore inFlight = new Semaphore(256);
  private final IdentityProvider identityProvider;
  private final PartnerQualificationProvider partnerQualificationProvider;
  private final EmergencyHandoverProvider emergencyHandoverProvider;
  private final GeolocationProvider geolocationProvider;

  public MockExternalServicesFactory(
      SimulationSettings settings, ScheduledExecutorService externalSimulationScheduler) {
    this(settings, externalSimulationScheduler, false);
  }

  public MockExternalServicesFactory(
      SimulationSettings settings,
      ScheduledExecutorService externalSimulationScheduler,
      boolean demoIdentitiesEnabled) {
    identityProvider =
        new MockIdentityProvider(
            settings, externalSimulationScheduler, inFlight, demoIdentitiesEnabled);
    partnerQualificationProvider =
        new MockPartnerQualificationProvider(settings, externalSimulationScheduler, inFlight);
    emergencyHandoverProvider =
        new MockEmergencyHandoverProvider(settings, externalSimulationScheduler, inFlight);
    geolocationProvider =
        new MockGeolocationProvider(settings, externalSimulationScheduler, inFlight);
  }

  @Override
  public IdentityProvider identityProvider() {
    return identityProvider;
  }

  @Override
  public PartnerQualificationProvider partnerQualificationProvider() {
    return partnerQualificationProvider;
  }

  @Override
  public EmergencyHandoverProvider emergencyHandoverProvider() {
    return emergencyHandoverProvider;
  }

  @Override
  public GeolocationProvider geolocationProvider() {
    return geolocationProvider;
  }

  static <T> CompletionStage<T> simulate(
      SimulationSettings settings,
      ScheduledExecutorService scheduler,
      Semaphore inFlight,
      Outcome outcome,
      Supplier<T> success,
      Supplier<T> negative) {
    if (!inFlight.tryAcquire()) {
      return CompletableFuture.failedFuture(
          new ExternalProviderException("Simulated provider capacity is exhausted"));
    }
    CompletableFuture<T> completion = new CompletableFuture<>();
    ScheduledFuture<?> timeout;
    ScheduledFuture<?> response = null;
    try {
      timeout =
          scheduler.schedule(
              () ->
                  completion.completeExceptionally(
                      new TimeoutException("Simulated provider timed out")),
              settings.timeout().toMillis(),
              TimeUnit.MILLISECONDS);
      if (outcome != Outcome.TIMEOUT) {
        response =
            scheduler.schedule(
                () -> {
                  if (outcome == Outcome.ERROR) {
                    completion.completeExceptionally(
                        new ExternalProviderException("Simulated provider failed"));
                  } else {
                    completion.complete((outcome == Outcome.NEGATIVE ? negative : success).get());
                  }
                },
                settings.delay().toMillis(),
                TimeUnit.MILLISECONDS);
      }
    } catch (RuntimeException exception) {
      inFlight.release();
      return CompletableFuture.failedFuture(
          new ExternalProviderException("Simulated provider is unavailable"));
    }
    ScheduledFuture<?> scheduledResponse = response;
    completion.whenComplete(
        (value, failure) -> {
          timeout.cancel(false);
          if (scheduledResponse != null) {
            scheduledResponse.cancel(false);
          }
          inFlight.release();
        });
    return completion;
  }

  public enum Outcome {
    SUCCESS,
    NEGATIVE,
    ERROR,
    TIMEOUT
  }

  @ConfigurationProperties("echo.simulation")
  public record SimulationSettings(
      @DefaultValue("SUCCESS") Outcome identityAuthentication,
      @DefaultValue("SUCCESS") Outcome parentalAuthorization,
      @DefaultValue("SUCCESS") Outcome helperQualification,
      @DefaultValue("SUCCESS") Outcome supervisorQualification,
      @DefaultValue("SUCCESS") Outcome emergencyHandover,
      @DefaultValue("SUCCESS") Outcome geolocation,
      @DefaultValue("CALLER") IdentityProvider.Role identityRole,
      @DefaultValue("ADULT") IdentityProvider.AgeCategory identityAgeCategory,
      @DefaultValue("PT0S") Duration delay,
      @DefaultValue("PT2S") Duration timeout) {
    public SimulationSettings {
      Duration maximumWait = Duration.ofSeconds(30);
      if (delay.isNegative()
          || timeout.isNegative()
          || timeout.isZero()
          || delay.compareTo(maximumWait) > 0
          || timeout.compareTo(maximumWait) > 0) {
        throw new IllegalArgumentException("Invalid simulated provider timing configuration");
      }
    }
  }

  @Configuration(proxyBeanMethods = false)
  @EnableConfigurationProperties(SimulationSettings.class)
  public static class FactoryConfiguration {
    @Bean(destroyMethod = "shutdown")
    ScheduledExecutorService externalSimulationScheduler() {
      ThreadFactory threadFactory =
          task -> {
            Thread thread = new Thread(task, "echo-simulated-provider");
            thread.setDaemon(true);
            return thread;
          };
      return java.util.concurrent.Executors.newSingleThreadScheduledExecutor(threadFactory);
    }

    @Bean
    ExternalServicesFactory externalServicesFactory(
        SimulationSettings settings,
        ScheduledExecutorService externalSimulationScheduler,
        @Value("${echo.simulation.demo-identities-enabled:false}") boolean demoIdentitiesEnabled) {
      return new MockExternalServicesFactory(
          settings, externalSimulationScheduler, demoIdentitiesEnabled);
    }
  }

  public static final class ExternalProviderException extends RuntimeException {
    private ExternalProviderException(String message) {
      super(message);
    }
  }
}
