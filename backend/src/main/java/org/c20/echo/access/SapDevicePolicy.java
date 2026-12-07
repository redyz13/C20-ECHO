package org.c20.echo.access;

import java.time.Duration;
import java.time.Instant;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
public class SapDevicePolicy {
  private final int maximumAdmissions;
  private final Duration admissionWindow;

  public SapDevicePolicy(
      @Value("${echo.sap.maximum-admissions:3}") int maximumAdmissions,
      @Value("${echo.sap.admission-window:PT24H}") Duration admissionWindow) {
    if (maximumAdmissions < 1 || admissionWindow.isZero() || admissionWindow.isNegative()) {
      throw new IllegalArgumentException("Safe Access Path policy must be positive");
    }
    this.maximumAdmissions = maximumAdmissions;
    this.admissionWindow = admissionWindow;
  }

  public int maximumAdmissions() {
    return maximumAdmissions;
  }

  public Instant windowStart(Instant now) {
    return now.minus(admissionWindow);
  }
}
