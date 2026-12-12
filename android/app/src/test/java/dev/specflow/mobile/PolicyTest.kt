package dev.specflow.mobile

import org.junit.Assert.*
import org.junit.Test

class PolicyTest {
    @Test fun authorCannotDecideEvenAsOwner() {
        assertFalse(allowed("Owner", "In Review", true, true, false).decide)
    }
    @Test fun assignedReviewerCanDecide() {
        assertTrue(allowed("Reviewer", "In Review", false, true, false).decide)
    }
    @Test fun conflictRequiresEditingAndFreshApproval() {
        val policy = allowed("Analyst", "Approved", true, false, true)
        assertTrue(policy.edit)
        assertFalse(policy.publish)
    }
    @Test fun developerCanOnlyRead() {
        assertEquals(Actions(false, false, false, false), allowed("Developer", "Approved", true, true, false))
    }
}
