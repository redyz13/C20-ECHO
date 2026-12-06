package org.c20.echo.integrations;

import java.util.Optional;
import java.util.concurrent.CompletionStage;

public interface GeolocationProvider {
  CompletionStage<Optional<SimulatedLocation>> locate();

  record SimulatedLocation(String regionCode) {}
}
