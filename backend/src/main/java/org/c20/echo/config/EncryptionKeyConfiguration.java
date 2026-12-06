package org.c20.echo.config;

import java.util.HexFormat;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.beans.factory.annotation.Value;

@Configuration(proxyBeanMethods = false)
public class EncryptionKeyConfiguration {
  @Bean
  @ConditionalOnProperty(name = "echo.encryption.enabled", havingValue = "true")
  SecretKey encryptionKey(@Value("${echo.encryption.key:}") String configuredKey) {
    if (configuredKey == null || !configuredKey.matches("[0-9a-fA-F]{64}")) {
      throw new IllegalStateException("Invalid required echo.encryption.key configuration");
    }
    return new SecretKeySpec(HexFormat.of().parseHex(configuredKey), "AES");
  }

  @Bean
  @ConditionalOnProperty(name = "echo.encryption.enabled", havingValue = "true")
  AuthenticatedEncryptionService authenticatedEncryptionService(SecretKey encryptionKey) {
    return new AuthenticatedEncryptionService(encryptionKey);
  }
}
