package service

import (
	"github.com/mhsanaei/3x-ui/v3/internal/database"
	"github.com/mhsanaei/3x-ui/v3/internal/database/model"
	"strings"
	"testing"
)

func TestPersonalScopedSubscription(t *testing.T) {
	setupBulkDB(t)
	first, err := PersonalSubscriptionID(1)
	if err != nil || len(first) != 32 {
		t.Fatalf("subscription: %v", err)
	}
	again, err := PersonalSubscriptionID(1)
	if err != nil || first != again {
		t.Fatal("subscription changed")
	}
	other, err := PersonalSubscriptionID(2)
	if err != nil || other == first {
		t.Fatal("accounts share subscription")
	}
	if _, err = PersonalSubscriptionID(0); err == nil {
		t.Fatal("anonymous subscription")
	}
}

func TestPersonalPurgeAndSource(t *testing.T) {
	client, ib, settings := setupPagingServices(t)
	_, seeds := seedPagingClients(t)
	db := database.GetDB()
	var inbound model.Inbound
	if err := db.Where("protocol = ?", "vless").First(&inbound).Error; err != nil {
		t.Fatal(err)
	}
	if err := db.Model(&inbound).Update("tag", "relay-in-14800").Error; err != nil {
		t.Fatal(err)
	}
	for _, source := range []string{"relay", "inbound", "standalone"} {
		r, err := client.ListPaged(ib, settings, ClientPageParams{Source: source, PageSize: 100})
		if err != nil {
			t.Fatal(err)
		}
		expected := 0
		for _, s := range seeds {
			has := false
			for _, id := range s.inbounds {
				if id == inbound.Id {
					has = true
				}
			}
			if source == "relay" && has || source == "standalone" && len(s.inbounds) == 0 || source == "inbound" && !has && len(s.inbounds) > 0 {
				expected++
			}
		}
		if r.Filtered != expected {
			t.Fatalf("%s: got %d want %d", source, r.Filtered, expected)
		}
	}
	ib.PurgeDetached = true
	if _, err := ib.DelInbound(inbound.Id); err != nil {
		t.Fatal(err)
	}
	for _, s := range seeds {
		var n int64
		if err := db.Model(&model.ClientRecord{}).Where("email = ?", s.email).Count(&n).Error; err != nil {
			t.Fatal(err)
		}
		want := int64(1)
		if len(s.inbounds) == 1 && s.inbounds[0] == inbound.Id {
			want = 0
		}
		if n != want {
			t.Errorf("%s: got %d want %d", strings.TrimSpace(s.email), n, want)
		}
	}
}
