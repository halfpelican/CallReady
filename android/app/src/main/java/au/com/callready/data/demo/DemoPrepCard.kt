package au.com.callready.data.demo

import kotlinx.serialization.Serializable

/**
 * A demo prep card in the shape of SPEC section 7 (`POST /prep-card`), used to check the demo files
 * in `demo-data/prep-cards/` before they are cached in Room.
 *
 * The spec names the fields and the maximums. It does not spell out the inside of a story
 * ("requirement -> suggested example from the resume, STAR outline"), so this model fixes one shape:
 * `{requirement, example, star: {situation, task, action, result}}`. The backend's Pydantic model
 * (S2-2) and the app's response model (S5-1) must use the same shape, or these files must be updated
 * to match them.
 *
 * Deliberately demo-only: the app's real prep-card model arrives with the Retrofit call in S5-1.
 */
@Serializable
data class DemoPrepCard(
    /** Two sentences. */
    val summary: String,
    /** At most [MAX_KEY_REQUIREMENTS]. */
    val keyRequirements: List<String>,
    val pitch60s: String,
    val stories: List<Story>,
    /** At most [MAX_LIKELY_QUESTIONS]. */
    val likelyQuestions: List<String>,
    /** At most [MAX_QUESTIONS_TO_ASK]. */
    val questionsToAsk: List<String>,
    /** Gaps to prepare for. May be empty. */
    val redFlags: List<String>,
) {

    /** A requirement from the ad matched to an example from the resume, as a STAR outline. */
    @Serializable
    data class Story(
        val requirement: String,
        val example: String,
        val star: Star,
    )

    @Serializable
    data class Star(
        val situation: String,
        val task: String,
        val action: String,
        val result: String,
    )

    /**
     * The problems with this card against SPEC section 7: a list over its maximum, or a blank
     * value. Empty when the card is valid.
     */
    fun problems(): List<String> = buildList {
        if (summary.isBlank()) add("summary is blank")
        if (pitch60s.isBlank()) add("pitch60s is blank")
        checkList("keyRequirements", keyRequirements, MAX_KEY_REQUIREMENTS)
        checkList("likelyQuestions", likelyQuestions, MAX_LIKELY_QUESTIONS)
        checkList("questionsToAsk", questionsToAsk, MAX_QUESTIONS_TO_ASK)
        checkList("redFlags", redFlags, max = null)
        stories.forEachIndexed { index, story ->
            val texts = listOf(
                "requirement" to story.requirement,
                "example" to story.example,
                "star.situation" to story.star.situation,
                "star.task" to story.star.task,
                "star.action" to story.star.action,
                "star.result" to story.star.result,
            )
            texts.filter { (_, text) -> text.isBlank() }.forEach { (name, _) -> add("stories[$index].$name is blank") }
        }
    }

    private fun MutableList<String>.checkList(name: String, items: List<String>, max: Int?) {
        if (max != null && items.size > max) add("$name has ${items.size} items; SPEC section 7 allows at most $max")
        items.forEachIndexed { index, item -> if (item.isBlank()) add("$name[$index] is blank") }
    }

    companion object {
        const val MAX_KEY_REQUIREMENTS: Int = 6
        const val MAX_LIKELY_QUESTIONS: Int = 6
        const val MAX_QUESTIONS_TO_ASK: Int = 3
    }
}
