package au.com.callready.ui.auth

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import au.com.callready.R
import au.com.callready.ui.applications.ApplicationDetailRoute
import au.com.callready.ui.applications.ApplicationsListRoute

/** Top-level destinations available when the device is signed in. */
enum class SignedInTab {
    APPLICATIONS,
    ACCOUNT,
}

/**
 * Signed-in shell hosting the Applications list, Application detail, and Account tabs (CR-01, CR-06).
 *
 * Navigation state ([selectedTab], [selectedApplicationId]) lives inside this composable so signing
 * out or token rejection automatically discards it when [AuthRootScreen] leaves the signed-in branch.
 */
@Composable
fun SignedInShell(
    uiState: AuthUiState.SignedIn,
    onSyncNow: () -> Unit,
    onRequestSignOut: () -> Unit,
    onDismissSignOutConfirmation: () -> Unit,
    onConfirmSignOut: () -> Unit,
    modifier: Modifier = Modifier,
) {
    SignedInShell(
        uiState = uiState,
        applicationsContent = { onOpenApplication, onOpenAccount, contentModifier ->
            ApplicationsListRoute(
                onOpenApplication = onOpenApplication,
                onOpenAccount = onOpenAccount,
                modifier = contentModifier,
            )
        },
        applicationDetailContent = { applicationId, onBack, contentModifier ->
            ApplicationDetailRoute(
                applicationId = applicationId,
                onBack = onBack,
                modifier = contentModifier,
            )
        },
        accountContent = { contentModifier ->
            SignedInScreen(
                uiState = uiState,
                onSyncNow = onSyncNow,
                onRequestSignOut = onRequestSignOut,
                onDismissSignOutConfirmation = onDismissSignOutConfirmation,
                onConfirmSignOut = onConfirmSignOut,
                modifier = contentModifier,
            )
        },
        modifier = modifier,
    )
}

/** Slot-injectable signed-in shell for previewing and Robolectric navigation testing without Hilt. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SignedInShell(
    uiState: AuthUiState.SignedIn,
    applicationsContent: @Composable (
        onOpenApplication: (String) -> Unit,
        onOpenAccount: () -> Unit,
        modifier: Modifier,
    ) -> Unit,
    applicationDetailContent: @Composable (
        applicationId: String,
        onBack: () -> Unit,
        modifier: Modifier,
    ) -> Unit,
    accountContent: @Composable (modifier: Modifier) -> Unit,
    modifier: Modifier = Modifier,
) {
    var selectedTab by rememberSaveable { mutableStateOf(SignedInTab.APPLICATIONS) }
    var selectedApplicationId by rememberSaveable { mutableStateOf<String?>(null) }

    val activeApplicationId = selectedApplicationId
    if (activeApplicationId != null) {
        BackHandler {
            selectedApplicationId = null
        }
        applicationDetailContent(
            activeApplicationId,
            { selectedApplicationId = null },
            modifier.fillMaxSize(),
        )
    } else {
        BackHandler(enabled = selectedTab == SignedInTab.ACCOUNT) {
            selectedTab = SignedInTab.APPLICATIONS
        }
        Scaffold(
            modifier = modifier.fillMaxSize(),
            topBar = {
                TopAppBar(
                    title = {
                        Text(
                            text = when (selectedTab) {
                                SignedInTab.APPLICATIONS -> stringResource(R.string.nav_applications)
                                SignedInTab.ACCOUNT -> stringResource(R.string.nav_account)
                            },
                        )
                    },
                )
            },
            bottomBar = {
                NavigationBar {
                    NavigationBarItem(
                        selected = selectedTab == SignedInTab.APPLICATIONS,
                        onClick = { selectedTab = SignedInTab.APPLICATIONS },
                        icon = {
                            Icon(
                                painter = painterResource(R.drawable.ic_nav_applications),
                                contentDescription = null,
                            )
                        },
                        label = { Text(stringResource(R.string.nav_applications)) },
                        modifier = Modifier.testTag("nav_tab_applications"),
                    )
                    val accountBadgeSemantics = if (uiState.unsentNoteCount > 0) {
                        pluralStringResource(
                            R.plurals.nav_account_unsent_notes_badge,
                            uiState.unsentNoteCount,
                            uiState.unsentNoteCount,
                        )
                    } else {
                        null
                    }
                    NavigationBarItem(
                        selected = selectedTab == SignedInTab.ACCOUNT,
                        onClick = { selectedTab = SignedInTab.ACCOUNT },
                        icon = {
                            AccountTabIcon(unsentNoteCount = uiState.unsentNoteCount)
                        },
                        label = { Text(stringResource(R.string.nav_account)) },
                        modifier = Modifier
                            .testTag("nav_tab_account")
                            .then(
                                if (accountBadgeSemantics != null) {
                                    Modifier.semantics { stateDescription = accountBadgeSemantics }
                                } else {
                                    Modifier
                                },
                            ),
                    )
                }
            },
        ) { innerPadding ->
            val contentModifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
            when (selectedTab) {
                SignedInTab.APPLICATIONS -> applicationsContent(
                    { applicationId -> selectedApplicationId = applicationId },
                    { selectedTab = SignedInTab.ACCOUNT },
                    contentModifier,
                )
                SignedInTab.ACCOUNT -> accountContent(contentModifier)
            }
        }
    }
}

@Composable
private fun AccountTabIcon(unsentNoteCount: Int) {
    if (unsentNoteCount > 0) {
        BadgedBox(
            badge = {
                Badge {
                    Text(
                        text = if (unsentNoteCount > 99) "99+" else unsentNoteCount.toString(),
                    )
                }
            },
        ) {
            Icon(
                painter = painterResource(R.drawable.ic_nav_account),
                contentDescription = null,
            )
        }
    } else {
        Icon(
            painter = painterResource(R.drawable.ic_nav_account),
            contentDescription = null,
        )
    }
}
