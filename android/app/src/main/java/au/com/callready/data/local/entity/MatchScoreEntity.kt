package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey
import androidx.room3.PrimaryKey
import java.time.Instant

/**
 * Resume-to-ad fit for one application (SPEC section 6, MatchScore; F7). One per application, so
 * [applicationId] is the primary key. Deleting the application deletes it.
 *
 * [score] is 0 to 100 as returned by `POST /match-score`; the range is not enforced here. The skill
 * lists are empty, never null, when there is nothing to list. [method] names the scorer, for
 * example a TF-IDF or embeddings version, so results from different methods can be told apart.
 */
@Entity(
    tableName = "match_score",
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class MatchScoreEntity(
    @PrimaryKey
    val applicationId: Long,
    val score: Int,
    val matchedSkills: List<String> = emptyList(),
    val missingSkills: List<String> = emptyList(),
    val method: String,
    val computedAt: Instant,
)
