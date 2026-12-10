package service

import (
	"crypto/rand"
	"encoding/hex"
	"errors"
	"strconv"

	"github.com/mhsanaei/3x-ui/v3/internal/database/model"
	"github.com/mhsanaei/3x-ui/v3/internal/xray"
	"gorm.io/gorm"
)

// The personal subscription is an unguessable bearer secret, scoped to one
// panel account. It is independent of the hostname, browser and session key.
func PersonalSubscriptionID(admin int) (string, error) {
	if admin < 1 {
		return "", errors.New("login required")
	}
	key := "personalSubscription." + strconv.Itoa(admin)
	var setting model.Setting
	err := runSerializedTx(func(tx *gorm.DB) error {
		err := tx.Where("key = ?", key).First(&setting).Error
		if err == nil {
			return nil
		}
		if !errors.Is(err, gorm.ErrRecordNotFound) {
			return err
		}
		var secret [16]byte
		if _, err = rand.Read(secret[:]); err != nil {
			return err
		}
		setting = model.Setting{Key: key, Value: hex.EncodeToString(secret[:])}
		return tx.Create(&setting).Error
	})
	return setting.Value, err
}

// Called inside the same transaction that detaches the deleted inbound.
// Previously standalone accounts and accounts still attached elsewhere survive.
func purgePersonalOrphans(tx *gorm.DB, candidates []int) error {
	for _, batch := range chunkInts(candidates, sqlInChunk) {
		var rows []model.ClientRecord
		if err := tx.Where("id IN ? AND NOT EXISTS (SELECT 1 FROM client_inbounds ci WHERE ci.client_id=clients.id)", batch).Find(&rows).Error; err != nil {
			return err
		}
		for _, rec := range rows {
			if err := adjustGroupBaselinesForRemovedTraffic(tx, []string{rec.Email}); err != nil {
				return err
			}
			if err := tx.Where("client_id = ?", rec.Id).Delete(&model.ClientExternalLink{}).Error; err != nil {
				return err
			}
			if err := tx.Delete(&model.ClientRecord{}, rec.Id).Error; err != nil {
				return err
			}
			if rec.SubID != "" {
				var others int64
				if err := tx.Model(&model.ClientRecord{}).Where("sub_id = ?", rec.SubID).Count(&others).Error; err != nil {
					return err
				}
				if others == 0 {
					if err := clearClientHwidsBySubIDTx(tx, rec.SubID); err != nil {
						return err
					}
				}
			}
			if rec.Email != "" {
				if err := tx.Where("email = ?", rec.Email).Delete(&xray.ClientTraffic{}).Error; err != nil {
					return err
				}
				if err := tx.Where("client_email = ?", rec.Email).Delete(&model.InboundClientIps{}).Error; err != nil {
					return err
				}
				if err := tx.Where("email = ?", rec.Email).Delete(&model.NodeClientTraffic{}).Error; err != nil {
					return err
				}
				if err := clearGlobalTraffic(tx, rec.Email); err != nil {
					return err
				}
			}
		}
	}
	return nil
}
