package org.c20.echo.integrations;

public interface ExternalServicesFactory {
  IdentityProvider identityProvider();

  PartnerQualificationProvider partnerQualificationProvider();

  EmergencyHandoverProvider emergencyHandoverProvider();

  GeolocationProvider geolocationProvider();
}
