package au.com.callready.data.remote

import kotlinx.serialization.Serializable

/** Body of `GET /health`, for example `{"status": "ok"}`. Unknown fields are ignored. */
@Serializable
data class HealthResponse(val status: String)
