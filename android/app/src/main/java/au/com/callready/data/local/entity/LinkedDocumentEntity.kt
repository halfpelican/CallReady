package au.com.callready.data.local.entity

import androidx.room3.Entity
import androidx.room3.ForeignKey

/**
 * The title and kind of one document linked to an application, so the phone can show what was
 * sent (CR-02; C-12, "Addition, S2-5", ruling 2). Never the document's text or file: those stay on
 * the server. Deleting the application deletes its links.
 *
 * One row per (application, document), the server's own uniqueness, so the pair is the key and
 * [applicationId] leads the key's index. [documentId] is the server's `document_id` as text.
 * [kind] reads null or unknown text as [DocumentKind.OTHER] (Benjamin's ruling). [title] stays
 * non-null for the reason given on [ApplicationEntity.roleTitle].
 *
 * [position] is the link's place in the sync's list for its application, from 0. The server
 * orders links by kind, then by when each was linked, which the phone is not sent, so the phone
 * keeps the order it receives instead of rebuilding it.
 */
@Entity(
    tableName = "linked_document",
    primaryKeys = ["applicationId", "documentId"],
    foreignKeys = [
        ForeignKey(
            entity = ApplicationEntity::class,
            parentColumns = ["id"],
            childColumns = ["applicationId"],
            onDelete = ForeignKey.CASCADE,
        ),
    ],
)
data class LinkedDocumentEntity(
    val applicationId: String,
    val documentId: String,
    val title: String,
    val kind: DocumentKind,
    val position: Int,
)
