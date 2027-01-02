# Findings

CLI already uses Platform.Constants.PROJECT_NAME when attaching the Platform container to the Project network. Use the same coordinate in the startup command. Existing recovery reads the last four command arguments and extracts the URL, independently of the identity prefix. The recovery fixture now includes a managed startup identity. Actual creation and coordinated live startup remain to be verified.
