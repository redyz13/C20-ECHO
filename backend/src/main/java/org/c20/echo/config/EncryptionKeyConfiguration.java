package org.c20.echo.config;

import java.util.HexFormat;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.c20.echo.security.AuthenticatedEncryptionService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Condition;
import org.springframework.context.annotation.ConditionContext;
import org.springframework.context.annotation.Conditional;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.env.Environment;
import org.springframework.core.type.AnnotatedTypeMetadata;

@Configuration(proxyBeanMethods = false)
public class EncryptionKeyConfiguration {
  @Bean
  @Conditional(EncryptionFeatureCondition.class)
  SecretKey encryptionKey(@Value("${echo.encryption.key:}") String configuredKey) {
    if (configuredKey == null || !configuredKey.matches("[0-9a-fA-F]{64}")) {
      throw new IllegalStateException("Invalid required echo.encryption.key configuration");
    }
    return new SecretKeySpec(HexFormat.of().parseHex(configuredKey), "AES");
  }

  @Bean
  @Conditional(EncryptionFeatureCondition.class)
  AuthenticatedEncryptionService authenticatedEncryptionService(SecretKey encryptionKey) {
    return new AuthenticatedEncryptionService(encryptionKey);
  }

  public static class EncryptionFeatureCondition implements Condition {
    @Override
    public boolean matches(ConditionContext context, AnnotatedTypeMetadata metadata) {
      Environment environment = context.getEnvironment();
      return environment.containsProperty("echo.encryption.key")
          || environment.getProperty("echo.encryption.enabled", Boolean.class, false);
    }
  }
}
