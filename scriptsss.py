from qgis.gui import QgsMapToolEmitPoint
from qgis.core import (
    QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry, 
    QgsPointXY, QgsPointLocator, QgsField,
    QgsFillSymbol, QgsRendererCategory, QgsCategorizedSymbolRenderer,
    QgsJsonUtils, QgsWkbTypes
)
from qgis.PyQt.QtCore import QVariant, Qt
from qgis.PyQt.QtGui import QCursor, QColor
from qgis.PyQt.QtWidgets import QApplication
import requests
import json
import traceback
from qgis.core import Qgis

class Izohrona(QgsMapToolEmitPoint):
    def __init__(self, canvas, iface):
        super().__init__(canvas)
        self.canvas = canvas
        self.iface = iface
        
        # Поиск слоя со станциями
        layers = QgsProject.instance().mapLayersByName('point_2')
        if layers:
            self.stationl = layers[0]
            print(f"Найден слой: {self.stationl.name()}")
        
        # Создаем или получаем слой для изохрон
        self.izohrona_l = self.get_or_create_layer()
        
        # API ключ
        self.api = 'eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6Ijg0NWU1Y2UxOGI2MTRhMDI4OWM5YTg1NDdkMDkyNzQxIiwiaCI6Im11cm11cjY0In0='
        
        self.times = [900, 1200, 1800]
        self.radius_find = 150
        
        self.setCursor(QCursor(Qt.CrossCursor))
        self.message('Кликните на станцию для построения изохрон')
    
    def get_or_create_layer(self):
        # Проверяем существующий слой
        layers = QgsProject.instance().mapLayersByName('Izochrona')
        if layers:
            layer = layers[0]
            print("Используем существующий слой Izochrona")
            # Очищаем слой
            layer.startEditing()
            layer.deleteFeatures([f.id() for f in layer.getFeatures()])
            layer.commitChanges()
            return layer
        
        # Создаем новый слой
        print("Создаем новый слой Izochrona")
        layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "Izochrona", "memory")
        
        # Добавляем поля
        prov = layer.dataProvider()
        prov.addAttributes([
            QgsField('station', QVariant.String),
            QgsField('minutes', QVariant.Int),
            QgsField('seconds', QVariant.Int)
        ])
        layer.updateFields()
        
        # Добавляем в проект
        QgsProject.instance().addMapLayer(layer)
        
        return layer
    
    def update_layer_style(self):
       
        # Создаем символы для разных минут
        symbols = {
            15: QgsFillSymbol.createSimple({
                'color': '255,0,0,80',
                'outline_color': 'black',
                'outline_width': '0.5'
            }),
            20: QgsFillSymbol.createSimple({
                'color': '0,255,0,80',
                'outline_color': 'black',
                'outline_width': '0.5'
            }),
            30: QgsFillSymbol.createSimple({
                'color': '0,0,255,80',
                'outline_color': 'black',
                'outline_width': '0.5'
            })
        }
        
        # Создаем категории
        categories = []
        for minutes, symbol in symbols.items():
            category = QgsRendererCategory(minutes, symbol, f'{minutes} минут')
            categories.append(category)
        
        # Применяем рендерер
        renderer = QgsCategorizedSymbolRenderer('minutes', categories)
        self.izohrona_l.setRenderer(renderer)
        
        # Обновляем слой
        self.izohrona_l.triggerRepaint()
        self.izohrona_l.updateExtents()
        self.canvas.refresh()
        
        print("Стиль слоя обновлен")
    
    def canvasReleaseEvent(self, event):
        point = self.toMapCoordinates(event.pos())
        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
        
        try:
            self.message('Ищем станцию...')
            station = self.find_station(point)
            
            if not station:
                self.message('Станция не найдена в радиусе 150 м', level=1)
                return
            
            self.message(f'Станция: {station["name"]}. Загружаем изохроны...')
            
            # Получаем изохроны
            response_data = self.get_isochrones(station['lon'], station['lat'])
            
            if not response_data:
                self.message('Ошибка получения изохрон', level=2)
                return
            
            # Сохраняем изохроны
            count = self.save_isochrones(response_data, station['name'])
            
            if count > 0:
                self.update_layer_style()
                
                if self.izohrona_l.featureCount() > 0:
                    self.canvas.setExtent(self.izohrona_l.extent())
                    self.canvas.refresh()
                
                self.message(f'Построено {count} изохрон для {station["name"]}')
            else:
                self.message('Не удалось создать изохроны', level=2)
                
        except Exception as e:
            error_msg = f'Ошибка: {str(e)}'
            print(error_msg)
            traceback.print_exc()
            self.message(error_msg, level=3)
        finally:
            QApplication.restoreOverrideCursor()
    
    def find_station(self, point):
        locator = QgsPointLocator(self.stationl)
        nearest = locator.nearestVertex(point, self.radius_find)
        
        if not nearest.isValid():
            return None
        
        feature = self.stationl.getFeature(nearest.featureId())
        if not feature.isValid():
            return None
        
        # Получаем название
        name = None
        for field_name in ['name', 'Name', 'Название', 'station']:
            if field_name in feature.fields().names():
                name = str(feature[field_name])
                break
        
        if not name:
            name = f"Станция_{feature.id()}"
        
        return {
            'name': name,
            'lon': nearest.point().x(),
            'lat': nearest.point().y(),
            'id': feature.id()
        }
    
    def get_isochrones(self, lon, lat):
        url = 'https://api.openrouteservice.org/v2/isochrones/foot-walking'
        headers = {
            'Authorization': self.api,
            'Content-Type': 'application/json'
        }
        
        data = {
            "locations": [[lon, lat]],
            'profile': 'cycling-regular',
            "range": self.times,
            "range_type": "time"
        }
        
        try:
            response = requests.post(url, json=data, headers=headers, timeout=30)
            
            if response.status_code != 200:
                print(f"Ошибка API: {response.status_code}")
                return None
            
            result = response.json()
            print(f"Получено {len(result.get('features', []))} изохрон")
            return result
            
        except Exception as e:
            print(f"Ошибка запроса: {e}")
            return None
    
    def save_isochrones(self, data, station_name):
        features = []
        features_data = data.get('features', [])
        
        print(f"\nСоздаем изохроны для {station_name}")
        
        for i, feature_data in enumerate(features_data):
            if i >= len(self.times):
                break
            
            seconds = self.times[i]
            minutes = seconds // 60
            
            # Получаем геометрию
            geometry_data = feature_data.get('geometry')
            if not geometry_data:
                print(f"   Нет геометрии для мин")
                continue
            
            try:
                # Используем QgsJsonUtils для парсинга GeoJSON (работает в старых версиях)
                geom_json = json.dumps(geometry_data)
                
                # Первый способ: через QgsJsonUtils.geometryFromGeoJson (если доступен)
                try:
                    geom = QgsJsonUtils.geometryFromGeoJson(geom_json)
                except (AttributeError, TypeError):
                    # Второй способ: через экспорт в WKT
                    # Создаем временный слой для импорта GeoJSON
                    temp_layer = QgsVectorLayer(f"Polygon?crs=EPSG:4326", "temp", "memory")
                    
                    # Пробуем импортировать через OGR
                    from qgis.core import QgsVectorLayer
                    import tempfile
                    import os
                    
                    # Сохраняем GeoJSON во временный файл
                    with tempfile.NamedTemporaryFile(mode='w', suffix='.geojson', delete=False) as f:
                        geojson_data = {
                            "type": "FeatureCollection",
                            "features": [{
                                "type": "Feature",
                                "geometry": geometry_data,
                                "properties": {}
                            }]
                        }
                        json.dump(geojson_data, f)
                        temp_file = f.name
                    
                    try:
                        # Загружаем из временного файла
                        temp_layer = QgsVectorLayer(temp_file, "temp", "ogr")
                        if temp_layer and temp_layer.isValid():
                            for feat in temp_layer.getFeatures():
                                geom = feat.geometry()
                                break
                    finally:
                        # Удаляем временный файл
                        try:
                            os.unlink(temp_file)
                        except:
                            pass
                
                if not geom or geom.isNull():
                    print(f" Не удалось создать геометрию для {minutes} мин")
                    continue
                
                # Проверяем и исправляем геометрию
                if not geom.isGeosValid():
                    print(f" Исправляем геометрию для {minutes} мин")
                    geom = geom.makeValid()
                    if geom.isNull():
                        continue
                
                # Проверяем тип геометрии
                if geom.type() != QgsWkbTypes.PolygonGeometry:
                    print(f"Не полигон для мин")
                    continue
                
                # Создаем feature
                feature = QgsFeature(self.izohrona_l.fields())
                feature.setGeometry(geom)
                feature.setAttributes([station_name, minutes, seconds])
                
                features.append(feature)
                print(f" Создана изохрона {minutes} мин, площадь: {geom.area():.2f}")
                
            except Exception as e:
                print(f" Ошибка для {minutes} мин: {e}")
                traceback.print_exc()
        
        # Добавляем в слой
        if features:
            print(f"\nДобавляем {len(features)} изохрон в слой...")
            
            self.izohrona_l.startEditing()
            self.izohrona_l.dataProvider().addFeatures(features)
            self.izohrona_l.commitChanges()
            self.izohrona_l.updateExtents()
            self.izohrona_l.triggerRepaint()
            self.canvas.refresh()
            
            print(f"Всего объектов в слое: {self.izohrona_l.featureCount()}")
            return len(features)
        
        print("\n Не удалось создать ни одной изохроны")
        return 0
    
    def message(self, text, level=0):
        levels = [Qgis.Info, Qgis.Warning, Qgis.Critical]
        self.iface.messageBar().pushMessage("Изохроны", text, levels[level], 3)

# Запуск
izohrona_tool = None

def start_project():
    global izohrona_tool
    try:
        canvas = iface.mapCanvas()
        izohrona_tool = Izohrona(canvas, iface)
        canvas.setMapTool(izohrona_tool)
    except Exception as e:
        print(f"Ошибка: {e}")
        traceback.print_exc()

start_project()
