# ---- Stage 1: build the JAR with Maven ----
FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /app

# Download dependencies first, so later builds reuse them
COPY pom.xml .
RUN mvn -B dependency:go-offline

# Copy the source code and build the JAR (tests run in GitHub Actions)
COPY src ./src
RUN mvn -B package -DskipTests

# ---- Stage 2: run the JAR on a smaller Java image ----
FROM eclipse-temurin:17-jre
WORKDIR /app

COPY --from=build /app/target/*.jar app.jar

# The importer reads productions from here
COPY MarkdownProductions ./MarkdownProductions

EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]