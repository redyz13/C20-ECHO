FROM eclipse-temurin:21.0.11_10-jdk-alpine@sha256:1ff763083f2993d57d0bf374ab10bb3e2cb873af6c13a04458ebbd3e0337dc76 AS java
WORKDIR /opt/echo/backend
ENV MAVEN_USER_HOME=/opt/echo/maven \
    MAVEN_OPTS="-Dmaven.repo.local=/opt/echo/maven/repository -Duser.home=/tmp"
COPY backend/mvnw backend/pom.xml ./
COPY backend/.mvn/wrapper/maven-wrapper.properties .mvn/wrapper/
RUN mkdir -p src/test/java \
    && printf 'class FormatterProbe { }\n' > src/test/java/FormatterProbe.java \
    && sh ./mvnw -B spotless:apply \
    && rm -rf src target \
    && chmod -R a+rX /opt/echo
ENTRYPOINT ["/bin/sh", "/opt/echo/backend/mvnw", "-o", "-B", "-f", "/work/backend/pom.xml"]

FROM node:22.23.5-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS frontend
WORKDIR /opt/echo/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --include=dev --ignore-scripts --no-audit --no-fund
ENTRYPOINT ["node", "/opt/echo/frontend/node_modules/prettier/bin/prettier.cjs", "--config", "/work/frontend/.prettierrc.json", "--ignore-path", "/work/frontend/.prettierignore", "--no-editorconfig", "--write", "--"]
