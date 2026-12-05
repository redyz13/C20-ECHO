package org.c20.echo.communication;

import java.util.Map;
import org.c20.echo.config.ClientOrigins;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.http.server.ServerHttpRequest;
import org.springframework.http.server.ServerHttpResponse;
import org.springframework.web.socket.WebSocketHandler;
import org.springframework.web.socket.config.annotation.EnableWebSocket;
import org.springframework.web.socket.config.annotation.WebSocketConfigurer;
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry;
import org.springframework.web.socket.handler.AbstractWebSocketHandler;
import org.springframework.web.socket.server.HandshakeInterceptor;

/** Registers the transport boundary while participant authorization is pending. */
@Configuration(proxyBeanMethods = false)
@EnableWebSocket
public class SignalingConfiguration implements WebSocketConfigurer {
  public static final String PATH = "/ws/signaling";

  private final ClientOrigins origins;

  public SignalingConfiguration(ClientOrigins origins) {
    this.origins = origins;
  }

  @Override
  public void registerWebSocketHandlers(WebSocketHandlerRegistry registry) {
    registry
        .addHandler(new AbstractWebSocketHandler() {}, PATH)
        .setAllowedOrigins(origins.allowedOrigins().toArray(String[]::new))
        .addInterceptors(new BootstrapHandshake());
  }

  private static class BootstrapHandshake implements HandshakeInterceptor {
    @Override
    public boolean beforeHandshake(
        ServerHttpRequest request,
        ServerHttpResponse response,
        WebSocketHandler handler,
        Map<String, Object> attributes) {
      response.setStatusCode(HttpStatus.FORBIDDEN);
      return false;
    }

    @Override
    public void afterHandshake(
        ServerHttpRequest request,
        ServerHttpResponse response,
        WebSocketHandler handler,
        Exception exception) {}
  }
}
