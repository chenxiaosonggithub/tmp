// SPDX-License-Identifier: GPL-2.0-only
/* Test fixture for an isolated 4 GiB x86-64 VM. Unload to free all pages. */
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/sizes.h>

static unsigned int order;
module_param(order, uint, 0444);

static LIST_HEAD(anchors);
static bool ready;
static unsigned long held;
module_param(held, ulong, 0444);

static void release_anchors(void)
{
	struct page *page, *next;

	list_for_each_entry_safe(page, next, &anchors, lru) {
		list_del(&page->lru);
		__free_page(page);
		if (!(--held % 128))
			cond_resched();
	}
}

/* Keep one page per block. Do not reclaim, compact or wake kswapd here. */
static int sweep(const char *val, const struct kernel_param *kp)
{
	gfp_t gfp = (GFP_HIGHUSER_MOVABLE & ~__GFP_RECLAIM) |
		    __GFP_NOWARN | __GFP_NOMEMALLOC;
	unsigned long limit = min(totalram_pages() / 4, SZ_1G / PAGE_SIZE);
	struct page *page;
	unsigned int i;

	if (!ready)
		return -EINVAL;
	if (sysfs_streq(val, "0")) {
		release_anchors();
		return 0;
	}
	if (!sysfs_streq(val, "1"))
		return -EINVAL;

	while (held < limit && (page = alloc_pages(gfp, order))) {
		split_page(page, order);
		list_add(&page->lru, &anchors);
		held++;
		for (i = 1; i < (1U << order); i++)
			__free_page(page + i);
		if (!(held % 128))
			cond_resched();
	}
	return 0;
}

static const struct kernel_param_ops sweep_ops = {
	.set = sweep,
};

static int __init ra_frag_init(void)
{
	if (order < 2 || order > 5 || PAGE_SIZE != 4096)
		return -EINVAL;
	ready = true;
	return 0;
}

module_param_cb(sweep, &sweep_ops, NULL, 0200);
module_init(ra_frag_init);
module_exit(release_anchors);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Create physical memory fragmentation for readahead tests");
